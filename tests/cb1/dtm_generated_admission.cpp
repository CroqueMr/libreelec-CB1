#include <array>
#include <cassert>
#include <cmath>
#include <vector>
#if __has_include("GeneratedCurveAdmission.h")
#include "GeneratedCurveAdmission.h"
using CB1::GeneratedCurveAdmission;
using Phase = GeneratedCurveAdmission::Phase;
static auto grid(double fps)
{
  std::vector<double> pts;
  for (unsigned n = 0; n <= unsigned(std::ceil(fps)); ++n) pts.push_back(n / fps);
  return pts;
}
static auto prime(double fps, uint64_t work, uint64_t outlier = 0)
{
  GeneratedCurveAdmission a;
  const auto pts = grid(fps);
  a.Begin(7);
  assert(a.Grid(pts, false));
  uint64_t ns = 100;
  for (unsigned i = 0; i + 1 < pts.size(); ++i)
  {
    a.Submit(7+i, ns);
    ns += i == 9 && outlier ? outlier : work;
    a.Completed(7+i, ns);
  }
  a.Predicted(7, ns+500000, 500000);
  return a;
}
int main()
{
  for (const double fps : {24., 24000./1001., 30.})
  {
    auto a = prime(fps, 8000000);
    assert(a.phase == Phase::Draw);
    a.Drawing(7, 2000000000);
    a.Drawing(7, 2005000000); // An already prepared head cannot restart its clock.
    assert(a.Remaining(7, 2010000000) > 0);
    assert(a.Finished(7, 2010000000, true));
    assert(a.phase == Phase::Admitted);
  }
  assert(prime(24, 44250000).phase == Phase::Refused);
  assert(prime(24, 10000000, 40000000).phase == Phase::Refused);
  auto drift = grid(24); drift[8] += .01;
  auto a = prime(24, 8000000);
  assert(!a.Grid(drift, false));
  a = prime(24, 8000000); a.Drawing(7, 100);
  assert(!a.Finished(8, 10000000, true));
  a = prime(24, 8000000); a.Drawing(7, 100);
  assert(!a.Finished(7, 10000000, false));
  a = prime(24, 8000000); a.Drawing(7, 100);
  assert(!a.Finished(7, 30000100, true));
  GeneratedCurveAdmission b; b.Begin(7);
  assert(!b.Grid(std::array{1.,1.04}, true));
  b.Begin(7); assert(b.Grid(grid(24), false));
  b.Submit(7, 100); b.Completed(8, 10000); b.Predicted(7, 10100, 100);
  assert(b.phase == Phase::Refused);
  b.Begin(7); assert(b.Grid(grid(24), false));
  b.Predicted(7, 10000, 50);
  assert(b.phase == Phase::Refused);
}
#else
int main() {assert(false && "R2 has no complete-cost admission before Pack reaches KMS");}
#endif
