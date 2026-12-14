#include "cores/VideoPlayer/CB1ToneCurveChoices.h"

#include <cassert>
#include <filesystem>
#include <fstream>

using namespace CB1::ToneCurves;

int main(int argc, char** argv)
{
  assert(argc == 2);
  // All playback choices participate in one registry, including not-yet-routed ones.
  unsigned active = 0, converted = 0, adaptive = 0;
  for (const auto& choice : PLAYBACK_CHOICES)
  {
    assert(FindPlaybackChoice(choice.source, choice.output, choice.method) == &choice);
    if (const auto circuit = VisibleCurve(choice.circuit))
    {
      ++active;
      if (*circuit >= CurveCircuit::SdrToLldv)
      {
        assert(ChoiceTransport(choice) == DVBRIDGE::OutputTransport::LLDV);
        ++converted;
      }
    }
    else
    {
      assert(choice.adaptive && !choice.circuit);
      ++adaptive;
    }
  }
  assert(PLAYBACK_CHOICES.size() == 27 && active == 25 && converted == 4 && adaptive == 2);
  assert(PlaybackChoices(CurveSource::Sdr, true).size() == 4);
  assert(PlaybackChoices(CurveSource::Sdr, false).size() == 3);
  assert(!PlaybackCurve(CurveSource::Sdr, 1));
  assert(PlaybackCurve(CurveSource::Sdr, 2) == CurveCircuit::SdrExpansionDv);
  assert(PlaybackCurve(CurveSource::Sdr, 7) == CurveCircuit::SdrToHdr10);
  assert(PlaybackChoices(CurveSource::Hdr10, true).size() == 5);
  assert(PlaybackChoices(CurveSource::Hdr10, false).size() == 3);
  assert(PlaybackChoices(CurveSource::Hdr10Plus, false).size() == 3);
  assert(PlaybackCurve(CurveSource::Sdr, 0) == CurveCircuit::SdrDefault);
  assert(PlaybackCurve(CurveSource::Hdr10, 0) == CurveCircuit::Hdr10Native);
  assert(static_cast<size_t>(CurveCircuit::SdrDefault) == 12);
  assert(static_cast<size_t>(CurveCircuit::Hdr10Native) == 13);
  assert(static_cast<size_t>(CurveCircuit::HlgNative) == 14);
  assert(static_cast<size_t>(CurveCircuit::Hdr10PlusKodiDefault) == 15);
  assert(static_cast<size_t>(CurveCircuit::DvKodiDefault) == 16);
  static_assert(CIRCUITS.size() == 28);
  static_assert(static_cast<size_t>(CurveCircuit::Hdr10ToDv) == 17);
  static_assert(static_cast<size_t>(CurveCircuit::HlgToDv) == 18);
  static_assert(static_cast<size_t>(CurveCircuit::Hdr10PlusToDv) == 19);
  static_assert(static_cast<size_t>(CurveCircuit::Hdr10PlusNative) == 20);
  static_assert(static_cast<size_t>(CurveCircuit::DvToHdr10Plus) == 21);
  static_assert(static_cast<size_t>(CurveCircuit::SdrExpansionHdr10) == 22);
  static_assert(static_cast<size_t>(CurveCircuit::SdrExpansionDv) == 23);
  constexpr std::array<std::string_view, 28> persistedKeys{
    "sdr-rendering", "sdr-hdr10", "hdr10-sdr", "hdr10-rendering", "dv-sdr", "dv-hdr10",
    "dv-hdr10-calibrated", "dv-lldv", "hlg-sdr", "hdr10plus-sdr", "dv-dv-reference",
    "dv-dv-master", "sdr-default", "hdr10-native", "hlg-native", "hdr10plus-kodi-default",
    "dv-kodi-default", "hdr10-dv", "hlg-dv", "hdr10plus-dv", "hdr10plus-native",
    "dv-hdr10plus", "sdr-expanded-hdr10", "sdr-expanded-dv", "sdr-lldv-rendering",
    "hdr10-lldv-rendering", "hdr10plus-lldv-rendering", "hlg-lldv-rendering"};
  for (size_t i = 0; i < persistedKeys.size(); ++i)
  {
    assert(CIRCUITS[i].circuit == static_cast<CurveCircuit>(i));
    assert(CIRCUITS[i].key == persistedKeys[i]);
  }
  assert(PlaybackCurve(CurveSource::Hdr10, 1) == CurveCircuit::Hdr10ToDv);
  assert(PlaybackCurve(CurveSource::Hlg, 1) == CurveCircuit::HlgToDv);
  assert(PlaybackCurve(CurveSource::Hdr10Plus, 3) == CurveCircuit::Hdr10PlusToDv);
  assert(PlaybackCurve(CurveSource::Hdr10Plus, 0) == CurveCircuit::Hdr10PlusKodiDefault);
  assert(PlaybackCurve(CurveSource::Dv, 2) == CurveCircuit::DvKodiDefault);
  assert(PlaybackCurve(CurveSource::Hdr10Plus, 5) == CurveCircuit::Hdr10PlusNative);
  assert(VisibleCurve(PlaybackCurve(CurveSource::Hdr10Plus, 5)) == CurveCircuit::Hdr10PlusNative);

  assert(PlaybackCurve(CurveSource::Hlg, 0) == CurveCircuit::HlgNative);
  assert(IsNativeCurveCircuit(CurveCircuit::HlgNative));
  assert(std::string(Describe(CurveCircuit::HlgNative)->key) == "hlg-native");
  assert(IsNativeCurveCircuit(CurveCircuit::SdrDefault));
  assert(!IsNativeCurveCircuit(CurveCircuit::SdrRendering));
  assert(RetiredPlaybackCircuit(CurveCircuit::SdrRendering));
  assert(PlaybackCurve(CurveSource::Sdr, 6) == CurveCircuit::SdrDefault);
  assert(ManagedCircuit(Route::SdrToSdr) == CurveCircuit::SdrDefault);
  assert(PlaybackCurve(CurveSource::Hdr10, 6) == CurveCircuit::Hdr10ToSdr);
  assert(PlaybackCurve(CurveSource::Dv, 1, 0) == CurveCircuit::DvToHdr10);
  assert(PlaybackCurve(CurveSource::Dv, 1, 1) == CurveCircuit::DvToHdr10Calibrated);
  assert(PlaybackCurve(CurveSource::Dv, 1, 2) == CurveCircuit::DvToHdr10Plus);
  assert(VisibleCurve(PlaybackCurve(CurveSource::Dv, 1, 2)) == CurveCircuit::DvToHdr10Plus);
  assert(PlaybackCurve(CurveSource::Dv, 0) == CurveCircuit::DvToDvReference);
  assert(PlaybackCurve(CurveSource::Dv, 4) == CurveCircuit::DvToDvMaster);
  assert(static_cast<size_t>(CurveCircuit::DvToDvMaster) == 11);
  assert(std::string(Describe(CurveCircuit::DvToDvMaster)->key) == "dv-dv-master");
  assert(!PlaybackCurve(CurveSource::Dv, 5));
  assert(PlaybackCurve(CurveSource::Hlg, 2) == CurveCircuit::HlgToSdr);
  assert(PlaybackCurve(CurveSource::Hdr10Plus, 4) == CurveCircuit::Hdr10PlusToSdr);
  assert(!FindPlaybackChoice(CurveSource::Hdr10, -99));
  assert(!PlaybackCurve(CurveSource::Hdr10, CUSTOM_HDR10));
  assert(!VisibleCurve(CurveCircuit::Hdr10Rendering));
  assert(!VisibleCurve(CurveCircuit::SdrExpansionHdr10));
  const std::string path = argv[1];
  const Library library(path);
  Snapshot empty;
  assert(library.Read(empty) && empty.curves.empty());
  std::ofstream(path) << R"({
    "version": 1,
    "curves": [
      {"id":25,"revision":3,"route":3,"name":"Film","targetNits":1000,"points":[[0,0],[100,80],[10000,1000]]}
    ],
    "assignments":[0,0,0,25]
  })";
  Snapshot snapshot;
  assert(library.Read(snapshot));
  const auto* legacy = snapshot.Assigned(CurveCircuit::Hdr10Native);
  assert(legacy && legacy->id == 25 && legacy->revision == 3);
  assert(FitsTarget(*legacy, Route::HdrToHdr10, 1000));
  assert(FitsTarget(*legacy, Route::HdrToHdr10, 2300));
  assert(!FitsTarget(*legacy, Route::HdrToHdr10, 999));
  assert(!FitsTarget(*legacy, Route::SdrToHdr10, 1000));
  assert(FitsDefaultCurve(*legacy, CurveCircuit::DvToHdr10, 0));
  assert(FitsDefaultCurve(*legacy, CurveCircuit::DvToHdr10, 400));
  assert(!FitsDefaultCurve(*legacy, CurveCircuit::DvToHdr10Calibrated, 400));
  assert(!FitsTarget(*legacy, Route::HdrToHdr10, 400));
  assert(FitsTarget(*legacy, Route::HdrToHdr10, 1000));
  assert(library.Assign(CurveCircuit::DvToHdr10Calibrated, 25) == Result::Ok);
  assert(library.Assign(CurveCircuit::DvToSdr, 25) == Result::Invalid);
  assert(library.Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::Hdr10Native)->id == 25);
  assert(snapshot.Assigned(CurveCircuit::DvToHdr10Calibrated)->id == 25);
  assert(library.Assign(CurveCircuit::Hdr10Native, 0) == Result::Ok);
  assert(library.Read(snapshot));
  assert(!snapshot.Assigned(CurveCircuit::Hdr10Native));
  assert(snapshot.Assigned(CurveCircuit::DvToHdr10Calibrated)->id == 25);
  assert(snapshot.curves.at(0).points.at(1).outputNits == 80);
  nlohmann::json saved;
  std::ifstream(path) >> saved;
  assert(saved.at("version") == 2);
  assert(saved.at("assignments").at("dv-hdr10-calibrated") == 25);

  // Keeping a new assignment (including an explicit off) must not resurrect the retired one.
  auto retired = saved;
  auto sdr = retired["curves"][0];
  sdr["id"] = 26;
  sdr["route"] = static_cast<unsigned>(Route::SdrToHdr10);
  sdr["name"] = "SDR conversion";
  sdr["points"] = {{0, 0}, {100, 1000}};
  retired["curves"].push_back(sdr);
  retired["assignments"]["hdr10-rendering"] = 25;
  retired["assignments"]["sdr-expanded-hdr10"] = 26;
  std::ofstream(path) << retired;
  assert(library.Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::Hdr10Native)->id == 25);
  assert(snapshot.Assigned(CurveCircuit::SdrToHdr10)->id == 26);
  assert(!snapshot.Assigned(CurveCircuit::Hdr10Rendering));
  retired["assignments"]["hdr10-native"] = 0;
  std::ofstream(path) << retired;
  assert(library.Read(snapshot) && !snapshot.Assigned(CurveCircuit::Hdr10Native));
  assert(snapshot.Find(25) && snapshot.Find(26));

  saved["assignments"]["future-hdr"] = 25;
  saved["assignments"]["future-unused"] = 101;
  std::ofstream(path) << saved;
  assert(library.Read(snapshot));
  assert(library.Assign(CurveCircuit::Hdr10Native, 25) == Result::Ok);
  std::ifstream(path) >> saved;
  assert(saved.at("assignments").at("future-hdr") == 25);
  assert(saved.at("assignments").at("future-unused") == 101);

  Curve duplicate = *snapshot.Find(25);
  duplicate.name = " FIlm ";
  assert(library.SaveNew(duplicate) == Result::DuplicateName);
  Curve invalid = *snapshot.Find(25);
  invalid.name = "Invalid";
  invalid.points.at(1).outputNits = -1;
  assert(library.SaveNew(invalid) == Result::Invalid);

  const auto directory = std::filesystem::path(path).parent_path() / "destination-directory";
  std::filesystem::create_directory(directory);
  assert(!detail::Replace(directory.string(), "data"));
  assert(std::filesystem::is_directory(directory));
  for (const auto& entry : std::filesystem::directory_iterator(directory.parent_path()))
    assert(!entry.path().filename().string().starts_with("destination-directory."));

  const std::string damaged = path + ".invalid";
  std::ofstream(damaged) << "{bad json";
  const Library invalidFile(damaged);
  assert(!invalidFile.Read(empty) && empty.curves.empty());
  auto toSave = *snapshot.Find(25);
  toSave.name = "Cannot save";
  assert(invalidFile.SaveNew(toSave) == Result::StorageError);
  std::string remains;
  std::ifstream(damaged) >> remains;
  assert(remains == "{bad");

  Curve changed = *snapshot.Find(25);
  const auto stale = changed.revision;
  changed.name = "Film revised";
  assert(library.SaveChanges(changed) == Result::Ok);
  assert(library.Delete(25, stale) == Result::Conflict);
  assert(library.Delete(25, changed.revision) == Result::Ok);
  const Library reopened(path);
  assert(reopened.Read(snapshot) && snapshot.curves.empty());
  assert(!snapshot.Assigned(CurveCircuit::Hdr10Native));
  assert(!snapshot.Assigned(CurveCircuit::DvToHdr10Calibrated));
  std::ifstream(path) >> saved;
  assert(!saved.at("assignments").contains("future-hdr"));
  assert(saved.at("assignments").at("future-unused") == 101);
  assert(reopened.SaveNew(changed) == Result::Ok);
  assert(changed.id > 101);
  const auto greatest = changed.id;
  assert(reopened.Delete(changed.id, changed.revision) == Result::Ok);
  assert(Library(path).SaveNew(changed) == Result::Ok && changed.id > greatest);

  const std::string migrated = path + ".legacy";
  std::ofstream(migrated) << R"({
    "version": 1,
    "curves": [
      {"id":14,"revision":1,"route":0,"name":"Sdr","targetNits":100,"points":[[0,0],[100,100]]},
      {"id":12,"revision":1,"route":1,"name":"Expand","targetNits":1000,"points":[[0,0],[100,1000]]},
      {"id":17,"revision":1,"route":2,"name":"Compress","targetNits":100,"points":[[0,0],[10000,100]]},
      {"id":18,"revision":1,"route":3,"name":"Hdr","targetNits":1000,"points":[[0,0],[10000,1000]]}
    ],
    "assignments":[14,12,17,18]
  })";
  const Library old(migrated);
  assert(old.Read(snapshot));
  assert(!snapshot.Assigned(CurveCircuit::SdrRendering));
  assert(snapshot.Assigned(CurveCircuit::SdrDefault)->id == 14);
  assert(snapshot.Assigned(CurveCircuit::SdrToHdr10)->id == 12);
  assert(snapshot.Assigned(CurveCircuit::Hdr10ToSdr)->id == 17);
  assert(snapshot.Assigned(CurveCircuit::Hdr10Native)->id == 18);
  assert(!snapshot.Assigned(CurveCircuit::HlgToSdr));
  assert(!snapshot.Assigned(CurveCircuit::Hdr10PlusToSdr));
  assert(!snapshot.Assigned(CurveCircuit::DvToDvReference));
  assert(old.Assign(CurveCircuit::DvToDvReference, 18) == Result::Ok);
  assert(old.Assign(CurveCircuit::DvToDvReference, 17) == Result::Invalid);
  assert(old.Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::DvToDvReference)->id == 18);
  assert(!snapshot.Assigned(CurveCircuit::DvToDvMaster));
  assert(old.Assign(CurveCircuit::DvToDvMaster, 18) == Result::Ok);
  assert(old.Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::DvToDvMaster)->id == 18);
  assert(snapshot.Assigned(CurveCircuit::SdrDefault)->id == 14);
  assert(snapshot.Assigned(CurveCircuit::Hdr10Native)->id == 18);
  assert(old.Assign(CurveCircuit::SdrDefault, 14) == Result::Ok);
  assert(old.Assign(CurveCircuit::Hdr10Native, 18) == Result::Ok);
  assert(old.Assign(CurveCircuit::Hdr10Native, 17) == Result::Invalid);
  assert(old.Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::SdrDefault)->id == 14);
  assert(snapshot.Assigned(CurveCircuit::Hdr10Native)->id == 18);
  assert(SourceSdrCurve(true, true, false, true) == CurveCircuit::DvToSdr);
  assert(!SourceSdrCurve(false, true, false, true));
  assert(SourceSdrCurve(false, false, true, false) == CurveCircuit::HlgToSdr);
  assert(SourceSdrCurve(false, false, false, true) == CurveCircuit::Hdr10PlusToSdr);
  assert(!SourceSdrCurve(false, false, false, false));
  assert(old.Assign(CurveCircuit::HlgToSdr, 17) == Result::Ok);
  assert(old.Assign(CurveCircuit::Hdr10PlusToSdr, 17) == Result::Ok);
  assert(old.Assign(CurveCircuit::HlgToSdr, 18) == Result::Invalid);
  assert(old.Assign(CurveCircuit::Hdr10PlusToSdr, 0) == Result::Ok);
  assert(old.Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::HlgToSdr)->id == 17);
  assert(!snapshot.Assigned(CurveCircuit::Hdr10PlusToSdr));
  assert(snapshot.Assigned(CurveCircuit::Hdr10ToSdr)->id == 17);
  assert(!snapshot.Assigned(CurveCircuit::SdrExpansionHdr10));
  assert(!snapshot.Assigned(CurveCircuit::SdrExpansionDv));
  auto dvExpansion = *snapshot.Find(12);
  dvExpansion.name = "Expand to DV";
  dvExpansion.targetNits = 600;
  dvExpansion.points.back().outputNits = 600;
  assert(old.SaveNew(dvExpansion) == Result::Ok);
  assert(old.Assign(CurveCircuit::SdrExpansionHdr10, 12) == Result::Invalid);
  assert(old.Assign(CurveCircuit::SdrExpansionDv, dvExpansion.id) == Result::Ok);
  assert(old.Assign(CurveCircuit::SdrExpansionDv, 18) == Result::Invalid);
  assert(Library(migrated).Read(snapshot));
  assert(snapshot.Assigned(CurveCircuit::SdrToHdr10)->id == 12);
  assert(snapshot.Assigned(CurveCircuit::SdrExpansionDv)->id == dvExpansion.id);
  std::ifstream(migrated) >> saved;
  assert(saved.at("assignments").at("sdr-hdr10") == 12);
  assert(saved.at("assignments").at("sdr-default") == 14);
  assert(!saved.at("assignments").contains("sdr-rendering"));
  auto migratedSdr = saved;
  auto& legacySdr = migratedSdr.at("assignments");
  legacySdr.erase("sdr-default");
  legacySdr["sdr-rendering"] = uint64_t{14};
  Snapshot sdrOnly;
  assert(detail::Decode(migratedSdr, sdrOnly));
  assert(sdrOnly.Assigned(CurveCircuit::SdrDefault)->id == 14);
  assert(!sdrOnly.Assigned(CurveCircuit::SdrRendering));
  legacySdr["sdr-default"] = uint64_t{0};
  Snapshot keepDisabled;
  assert(detail::Decode(migratedSdr, keepDisabled));
  assert(!keepDisabled.Assigned(CurveCircuit::SdrDefault));
  assert(keepDisabled.Find(14));
  assert(old.Assign(CurveCircuit::SdrRendering, 14) == Result::Invalid);
  assert(!saved.at("assignments").contains("sdr-expanded-hdr10"));
  assert(saved.at("assignments").at("sdr-expanded-dv") == dvExpansion.id);
  assert(Library(migrated).Read(snapshot));
  assert(!snapshot.Assigned(CurveCircuit::SdrExpansionHdr10));
  assert(snapshot.Assigned(CurveCircuit::SdrToHdr10)->id == 12);
  assert(snapshot.Assigned(CurveCircuit::SdrExpansionDv)->id == dvExpansion.id);
  for (unsigned source = 0; source < 4; ++source)
  {
    Curve curve;
    curve.route = static_cast<Route>(source);
    curve.targetNits = 100;
    curve.points = {{0, 0}, {SourcePeak(curve.route), 100}};
    for (unsigned destination = 0; destination < 4; ++destination)
      assert(FitsTarget(curve, static_cast<Route>(destination), 100) == (source == destination));
  }
}
