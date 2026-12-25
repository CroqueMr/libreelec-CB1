"""Keep the verified Generic scheduler idle-scan budget."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class SchedulerIdleScanBudget(unittest.TestCase):
    def test_scan_budget_matches_rc4_for_small_and_large_llc(self):
        location = os.environ.get("CB1_KERNEL_SOURCE")
        if not location:
            self.skipTest("Set CB1_KERNEL_SOURCE to the patched kernel tree")
        source = (Path(location) / "kernel/sched/fair.c").read_text()
        start = source.index("/* equation [2] */",
                             source.index("static void update_idle_cpu_scan("))
        end = source.index("if ((int)y != sd_share->nr_idle_scan)", start)
        formula = source[start:end]
        program = """
#include <stdint.h>
#include <stdio.h>
typedef uint64_t u64;
#define SCHED_CAPACITY_SCALE 1024u
#define do_div(n, base) ((n) /= (base))
#define max(a,b) ((a) > (b) ? (a) : (b))
#define min_t(t,a,b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
static u64 budget(u64 y, unsigned int llc_weight)
{
""" + formula + """
    return y;
}
int main(void)
{
    const unsigned int sizes[] = {1, 2, 4, 8, 12, 16, 32, 64, 128};
    for (unsigned int i = 0; i < sizeof(sizes) / sizeof(sizes[0]); ++i)
        for (u64 y = 0; y <= SCHED_CAPACITY_SCALE; ++y) {
            const u64 expected = y * sizes[i] / SCHED_CAPACITY_SCALE;
            if (budget(y, sizes[i]) != expected) {
                fprintf(stderr, "LLC %u: scan budget mismatch at %llu\\n",
                        sizes[i], (unsigned long long)y);
                return 1;
            }
        }
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as temporary:
            c_file = Path(temporary) / "sis_budget.c"
            binary = Path(temporary) / "sis_budget"
            c_file.write_text(program)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            str(c_file), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)
