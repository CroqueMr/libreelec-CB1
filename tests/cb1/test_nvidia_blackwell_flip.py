"""Exercise both sides of the Blackwell flip workaround from the shipped patches."""
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


def additions(pattern):
    patch, = ROOT.glob(pattern)
    return "\n".join(line[1:] for line in patch.read_text().splitlines()
                     if line.startswith("+") and not line.startswith("+++"))


class BlackwellFlip(unittest.TestCase):
    def test_driver_scope_and_retry(self):
        fb = additions("projects/Generic/patches/linux/linux-9995-*.patch")
        cp = additions("packages/graphics/nvidia-open-kernel-modules/patches/*-9019-*.patch")
        for code in (fb, cp):
            self.assertIn("#include <drm/drm_cb1_nvidia.h>", code)

        def function(name):
            start = fb.index("static " + name)
            return fb[start:fb.index("\n}", start) + 2]

        program = """
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#define PCI_VENDOR_ID_NVIDIA 0x10de
struct device { bool pci; };
struct pci_dev { struct device base; unsigned vendor, device; };
struct drm_driver { const char *name; };
struct drm_device {
    struct device *dev;
    struct drm_driver *driver;
    bool atomic;
    struct { bool mutex, connection_mutex; } mode_config;
};
#define dev_is_pci(d) ((d)->pci)
#define to_pci_dev(d) ((struct pci_dev *)(d))
#define drm_drv_uses_atomic_modeset(d) ((d)->atomic)
""" + function("inline bool drm_cb1_nvidia_blackwell") + """
""" + function("bool drm_fb_helper_skip_config_mutex") + """

/* Observe which lock is held when the worker waits for connection_mutex. */
static bool busy, retried, global_first, updated;
#define mutex_lock(m) (*(m) = true)
#define drm_modeset_lock(m, ctx) do { global_first = dev->mode_config.mutex; *(m) = true; } while (0)
#define mutex_trylock(m) (!busy && (*(m) = true))
#define drm_modeset_unlock(m) (*(m) = false)
#define atomic_read(p) (*(p))
#define schedule_delayed_work(w, delay) do { assert(delay == 1); retried = true; } while (0)

static void worker(struct drm_device *dev, bool enabled)
{
    struct { bool enable_event_handling; } state = {enabled}, *nv_dev = &state;
""" + cp[cp.index("    if (drm_cb1_nvidia_blackwell"):] + """
    assert(dev->mode_config.mutex && dev->mode_config.connection_mutex);
    updated = true;
    dev->mode_config.mutex = dev->mode_config.connection_mutex = false;
}

static void check(struct drm_device *d, bool affected)
{
    assert(drm_fb_helper_skip_config_mutex(d) == affected);
    for (int attempt = 0; attempt < 3; ++attempt) {
        busy = attempt < 2;
        bool enabled = attempt != 0;
        retried = updated = false;
        worker(d, enabled);
        assert(global_first == !affected);
        assert(retried == (affected && busy && enabled));
        assert(updated == !(affected && busy));
        assert(!d->mode_config.mutex && !d->mode_config.connection_mutex);
    }
}

int main(void)
{
    struct pci_dev gpu = {{true}, PCI_VENDOR_ID_NVIDIA, 0};
    struct drm_driver driver = {"nvidia-drm"};
    struct drm_device drm = {&gpu.base, &driver, true, {0}};
    const unsigned blackwell[] = {0x2b85, 0x2bb1, 0x2c02, 0x2d04, 0x2d19, 0x2d83, 0x2f58};
    const unsigned other[] = {0x1d01, 0x1e04, 0x2204, 0x2684, 0x2d03, 0x2e06, 0xffff};
    for (unsigned i = 0; i < sizeof(blackwell)/sizeof(*blackwell); ++i) {
        gpu.device = blackwell[i];
        check(&drm, true);
    }
    for (unsigned i = 0; i < sizeof(other)/sizeof(*other); ++i) {
        gpu.device = other[i];
        check(&drm, false);
    }
    gpu.device = 0x2d04;
    drm.atomic = false;
    assert(!drm_fb_helper_skip_config_mutex(&drm));
    drm.atomic = true;
    driver.name = "nouveau";
    assert(!drm_fb_helper_skip_config_mutex(&drm));
    driver.name = "nvidia-drm";
    gpu.vendor = 0x1002;
    check(&drm, false);
    gpu.vendor = PCI_VENDOR_ID_NVIDIA;
    gpu.base.pci = false;
    check(&drm, false);
    drm.dev = NULL;
    check(&drm, false);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "check"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-x", "c", "-", "-o", binary], input=program, text=True, check=True)
            subprocess.run([binary], check=True)
