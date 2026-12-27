from pathlib import Path
import unittest
import subprocess
import tempfile
from test_native_video_source import TREE, body as function_body
from localization_helpers import english_panel
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
PANEL=ROOT/'projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml'
PATCH=ROOT/'projects/Generic/patches/kodi/kodi-9999-zzzzzzzzz-player-information-layout.patch'
class PlayerColumns(unittest.TestCase):
 def test_fields_are_static_single_line_without_new_interactions(self):
  panel=english_panel(PANEL, TREE)
  row=panel.find('./include[@name="DVInfoRow"]')
  value=next(x for x in row.iter('control') if x.findtext('label')=='$PARAM[value]')
  self.assertEqual(value.get('type'),'label')
  self.assertEqual(value.findtext('wrapmultiline'),'false')
  self.assertEqual(value.findtext('scroll'),'false')
  text=PANEL.read_text(encoding='utf-8')
  for unwanted in ('type="fadelabel"','<scroll>true</scroll>','OK: details','Up/Down: more','9690'):
   self.assertNotIn(unwanted,text)
  patch=PATCH.read_text(encoding='utf-8')
  for unwanted in ('ACTION_SELECT_ITEM','ACTION_MOVE_UP','ACTION_PAGE_DOWN','SetScrollOffset','GUIDialogTextViewer','FitPanel'):
   self.assertNotIn(unwanted,patch)
 def test_analyzer_text_uses_the_panel_clip_and_restores_it(self):
  source=(TREE/'xbmc/dialogs/VideoAnalyzerPanel.cpp').read_text()
  render=function_body(source,'void CVideoAnalyzerPanel::Render()')
  self.assertRegex(render,r'if \(!gfx\.SetClipRegion\(left, top, width, height\)\)\s+return;')
  labels=render[render.index('gfx.SetClipRegion('):render.index('gfx.RestoreClipRegion();')]
  self.assertIn('v.panel.heading.Render(',labels)
  self.assertIn('CGUITextLayout::DrawText(',labels)
  self.assertEqual(labels.count('return;'),1)
 def test_native_o_handler_keeps_the_old_behavior(self):
  source=(TREE/'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
  start=source.index('bool CGUIDialogPlayerProcessInfo::OnAction(')
  body=source[source.index('{',start):].strip()
  for unwanted in ('ACTION_MOVE_UP','ACTION_MOVE_DOWN','ACTION_PAGE_UP','ACTION_PAGE_DOWN'):
   self.assertNotIn(unwanted,body)
  program=r'''
#include <cassert>
#include <initializer_list>
#include <memory>
constexpr int ACTION_PLAYER_PROCESS_INFO=7, ACTION_SELECT_ITEM=8, ACTION_NAV_BACK=9;
constexpr int ACTION_PREVIOUS_MENU=10, ACTION_MOVE_LEFT=11, ACTION_MOVE_RIGHT=12;
struct CVideoAnalyzerPanel {int tab=0;void Move(int step){tab+=step;}};
struct CAction {int id;int GetID()const{return id;}};
struct CGUIDialog {virtual ~CGUIDialog()=default;virtual bool OnAction(const CAction&){return false;}};
struct CDVPlaybackModes {static inline bool enabled=false;static inline int shown=0;
 static bool MenuEnabled(){return enabled;}static void ShowMenu(){++shown;}};
struct CGUIDialogPlayerProcessInfo:CGUIDialog {
 int closed=0;bool force=false;
 std::unique_ptr<CVideoAnalyzerPanel> m_analyzer;
 int m_nextRefresh=500;
 bool enhanced=false,visible=false;
 struct Value {bool flag;bool asBoolean() const{return flag;}};
 Value GetProperty(const char*) const{return {enhanced};}
 void SetProperty(const char*,bool enabled){visible=enabled;}
 void MarkDirtyRegion(){}
 void Close(bool f=false){++closed;force=f;}
 bool OnAction(const CAction& action) override BODY
};
int main(){
 CGUIDialogPlayerProcessInfo dialog;
 for(int action:{1,2,3,4,5,8,9,10,11,12})assert(!dialog.OnAction({action}));
 dialog.enhanced=true;
 for(int back:{ACTION_NAV_BACK,ACTION_PREVIOUS_MENU,ACTION_SELECT_ITEM}){
   assert(dialog.OnAction({ACTION_SELECT_ITEM})&&dialog.visible&&dialog.m_nextRefresh==0);
   assert(dialog.OnAction({ACTION_MOVE_RIGHT})&&dialog.m_analyzer->tab==1);
   assert(dialog.OnAction({ACTION_MOVE_LEFT})&&dialog.m_analyzer->tab==0);
   assert(dialog.OnAction({back})&&!dialog.visible&&!dialog.m_analyzer);
 }
 assert(dialog.closed==0&&CDVPlaybackModes::shown==0);
 assert(dialog.OnAction({7})&&dialog.closed==1&&!dialog.force);
 CDVPlaybackModes::enabled=true;
 assert(dialog.OnAction({7})&&dialog.closed==2&&dialog.force&&CDVPlaybackModes::shown==1);
}
'''.replace('BODY',body).replace('\\n#include','\n#include')
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);(root/'check.cpp').write_text(program)
   build=subprocess.run(['c++','-std=c++20','-DHAVE_DVBRIDGE','-Wall','-Wextra','-Werror',str(root/'check.cpp'),'-o',str(root/'check')],capture_output=True,text=True)
   self.assertEqual(build.returncode,0,build.stderr)
   run=subprocess.run([str(root/'check')],capture_output=True,text=True)
   self.assertEqual(run.returncode,0,run.stderr)
 def test_layout_preserves_pr92_geometry_and_has_no_scroller(self):
  panel=english_panel(PANEL, TREE)
  columns=panel.findall('./include[@name="DVProcessLayout"]/definition/control/control[@type="grouplist"]')
  self.assertEqual([x.findtext('left') for x in columns],['40','654','1268'])
  for column in columns:
   self.assertEqual(column.findtext('width'),'548')
   self.assertEqual(column.findtext('top'),'108')
   self.assertIsNone(column.find('onup'))
   self.assertIsNone(column.find('pagecontrol'))
  row=panel.find('./include[@name="DVInfoRow"]')
  dimensions={p.get('name'):p.get('default') for p in row.findall('param')}
  self.assertEqual(dimensions['labelwidth'],'252')
  self.assertEqual(dimensions['valueleft'],'264')
  source=(TREE/'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
  self.assertIn('const float height = 108.0f + content + 16.0f;',source)
  self.assertIn('surface->SetHeight(height + 40.0f);',source)
  self.assertIn('0, 20, FONT_STYLE_NORMAL',source)
  self.assertNotIn('list->SetHeight',source)
 def test_each_column_reserves_the_centered_divider_above_its_details(self):
  panel=ET.parse(PANEL)
  spacer=panel.find('./include[@name="DVColumnSpacer"]/definition/control')
  line=spacer.find('control[@type="image"]')
  self.assertEqual((line.findtext('width'),line.findtext('height')),('104','1'))
  self.assertEqual(line.find('texture').get('colordiffuse'),'FF69817E')
  self.assertEqual(spacer.findtext('height'),'56')
  self.assertIsNone(panel.find('./include[@name="DVColumnHeading"]//control[@type="image"]'))
  columns=panel.findall('./include[@name="DVProcessLayout"]/definition/control/control[@type="grouplist"]')
  self.assertEqual(len(columns),3)
  for column in columns:
   self.assertEqual(column.findtext('include'),'DVColumnSpacer')
   self.assertEqual(2*int(line.findtext('left'))+int(line.findtext('width')),int(column.findtext('width')))
   self.assertEqual(int(column.findtext('top'))+int(line.findtext('top')),156)
 def test_processing_contains_only_applied_levels_in_numeric_order(self):
  panel=english_panel(PANEL, TREE)
  row=panel.find('./include[@name="DVUsageChips"]')
  self.assertNotIn('DV.UnappliedBlocks',ET.tostring(row,encoding='unicode'))
  levels=[int(x.get('value')[1:]) for x in row.findall('.//param[@name="level"]')]
  self.assertEqual(levels,sorted(set(levels)))
 def test_raw_hdr10plus_remains_available_without_panel_summary(self):
  patch=PATCH.read_text()
  self.assertNotIn('+    if (!(active && data.profile && !data.output.hdr10AI))',patch)
  panel=english_panel(PANEL, TREE)
  dv=panel.find('./include[@name="DVInputDolbyVisionFields"]')
  self.assertIsNone(dv.find('.//param[@name="value"][@value="$INFO[Window(playerprocessinfo).Property(DV.HDR10PlusCarried)]"]'))
  self.assertIn('SetProperty("DV.HDR10PlusCarried"',patch)
  self.assertIn('const bool metadata = active && data.metadata;', (TREE/'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text())
 def test_static_source_rows_survive_reopening_with_an_active_dv_transport(self):
  panel=english_panel(PANEL, TREE)
  processing=panel.find('./include[@name="DVProcessLayout"]//control[@id="$PARAM[col2]"]')
  # On reopen DV.Transport is populated before Kodi resolves the includes.
  fields=processing.findall('./include[.="DVStaticHDRFields"]')
  self.assertEqual(len(fields),1)
  self.assertIsNone(fields[0].get('condition'))
  rows=panel.findall('./include[@name="DVStaticHDRFields"]/definition/include[@content="DVInfoRow"]')
  self.assertEqual(len(rows),2)
  conditions=[]
  for row,field in zip(rows,('SourceMastering','SourceLight')):
   prop=f'Window(playerprocessinfo).Property(DV.{field})'
   self.assertEqual(row.find('./param[@name="value"]').get('value'),f'$INFO[{prop}]')
   visible=f'!String.IsEmpty({prop}) + !String.IsEqual({prop},N/A)'
   self.assertEqual(row.find('./param[@name="visible"]').get('value'),visible)
   conditions.append(f'[{visible}]')
  self.assertEqual(panel.find('./expression[@name="DVHasStaticSourceMetadata"]').text,' | '.join(conditions))
 def test_forwarded_trims_have_dedicated_output_properties(self):
  panel=PANEL.read_text(encoding="utf8");patch=PATCH.read_text(encoding="utf8")
  for level in (2,8):
   self.assertIn(f'DV.OutputL{level}Targets',panel)
   self.assertIn(f'SetProperty("DV.OutputL{level}Targets"',patch)
 def test_source_metadata_values_are_in_the_processing_column(self):
  panel=english_panel(PANEL, TREE)
  columns=panel.findall('./include[@name="DVProcessLayout"]/definition/control/control[@type="grouplist"]')
  inputs, processing=([i.text for i in col.findall('include')] for col in columns[:2])
  for name in ('DVSourceMetadataFields','DVStaticHDRFields','DVHDR10PlusFields'):
   self.assertIn(name,processing)
   self.assertNotIn(name,inputs)
  dv=panel.find('./include[@name="DVInputDolbyVisionFields"]')
  self.assertIsNotNone(dv.find('.//param[@name="label"][@value="File metadata"]'))
  for label in ('L6 max / min','L6 MaxCLL / MaxFALL'):
   self.assertIsNone(dv.find(f'.//param[@name="label"][@value="{label}"]'))
   self.assertIsNotNone(panel.find(f'./include[@name="DVSourceMetadataFields"]//param[@name="label"][@value="{label}"]'))

 def test_panel_height_is_set_before_first_process(self):
  source=(TREE/'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
  init=source.split('void CGUIDialogPlayerProcessInfo::OnInitWindow()',1)[1].split('void CGUIDialogPlayerProcessInfo::OnDeinitWindow',1)[0]
  self.assertLess(init.index('RefreshInfo();'),init.index('CGUIDialog::OnInitWindow();'))
  self.assertLess(init.index('CGUIDialog::OnInitWindow();'),init.index('UpdatePanelHeight();'))
  self.assertIn('CTimeUtils::GetFrameTime()',init)

 def test_output_handles_native_and_sdr_without_inventing_unknown_signal(self):
  values=english_panel(PANEL, TREE).find('./variable[@name="DVOutputFormat"]').findall('value')
  for signal in ('sdr','hlg','hdr10','hdr10plus','dolbyvision'):
   self.assertTrue(any('videooutputhdrtype),'+signal+')' in v.get('condition','') for v in values))
  sdr=[(v.text,v.get('condition')) for v in values if 'videooutputhdrtype),sdr)' in v.get('condition','')]
  output_is_sdr='String.IsEqual(Player.Process(videooutputhdrtype),sdr)'
  self.assertEqual(sdr, [
   (f'SDR {gamut}',f'{output_is_sdr} + String.IsEqual(Window(playerprocessinfo).Property(DV.SDROutputGamut),{gamut})')
   for gamut in ('BT.709','BT.2020')
  ]+[('SDR',output_is_sdr)])
  self.assertEqual(values[-1].text,'Kodi output')
 def test_requested_panel_fields_are_removed(self):
  panel=english_panel(PANEL, TREE)
  labels={p.get('value') for p in panel.findall('.//include[@content="DVInfoRow"]/param[@name="label"]')}
  for label in ('Also carried','Presentation','Language','Subtitles'):
   self.assertNotIn(label,labels)
  self.assertIsNone(panel.find('./variable[@name="DVSubtitleLanguage"]'))
 def test_native_circuit_colour_requires_a_confirmed_link(self):
  panel=ET.parse(PANEL)
  native=panel.find('./expression[@name="DVNativePanelMode"]').text
  self.assertEqual(native.split(' | '),[
   'String.IsEqual(Window(playerprocessinfo).Property(DV.Mode),$LOCALIZE[%s])'%label
   for label in (42656,41310,41311)]+['$EXP[DVNativeHDR10Plus]'])
  plus=panel.find('./expression[@name="DVNativeHDR10Plus"]').text
  self.assertEqual(plus.split(' + '),[
   'String.IsEqual(Player.Process(videooutputhdrtype),hdr10plus)',
   'String.IsEqual(Window(playerprocessinfo).Property(DV.ProcessingVisible),false)',
   '!String.IsEqual(Window(playerprocessinfo).Property(DV.Mode),$LOCALIZE[40866])'])
  condition=panel.find('./variable[@name="DVPanelMode"]/value').get('condition')
  self.assertIn('$EXP[DVNativePanelMode]',condition)
  for pending in ('OutputStage','Fallback'):
   self.assertIn('String.IsEmpty(Window(playerprocessinfo).Property(DV.%s))'%pending,condition)
  self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.LinkFormat))',condition)
  self.assertIn('!String.IsEqual(Window(playerprocessinfo).Property(DV.LinkFormat),$LOCALIZE[40851])',condition)
  self.assertNotIn('DVNativePanelMode',panel.find('./variable[@name="DVRenderMeterColor"]/value').get('condition'))
 def test_active_green_retains_the_accepted_cb1_output_path(self):
  panel=english_panel(PANEL, TREE)
  for name in ('DVPanelMode','DVRenderMeterColor'):
   values=panel.find('./variable[@name="'+name+'"]').findall('value')
   active=values[0]
   self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.Transport))',active.get('condition',''))
   self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.Mode))',active.get('condition',''))
   self.assertIn('FF65E18D',active.text)
   for inactive in values[1:]:
    self.assertNotIn('65E18D',inactive.text)
  mode=panel.find('./variable[@name="DVPanelMode"]').findall('value')
  self.assertEqual(mode[0].text,'[COLOR FF65E18D]$INFO[Window(playerprocessinfo).Property(DV.Mode)][/COLOR]')
  self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.Mode))',mode[1].get('condition',''))
  self.assertEqual(mode[1].text,'$INFO[Window(playerprocessinfo).Property(DV.Mode)]')
  self.assertEqual(mode[-1].text,'Kodi Default')
 def test_panel_has_no_translucent_surface_or_inherited_fade(self):
  panel=english_panel(PANEL, TREE)
  dialog=ET.parse(PANEL.with_name('DialogPlayerProcessInfo.xml'))
  self.assertFalse(dialog.findall('.//animation'))
  rounded={('DVProcessLayout','texture'):('cb1-glass.png','60,60,60,150'),
           ('DVMeters','texture'):('cb1-white.png',None),
           ('DVBlockChip','texture'):('cb1-chip.png','6'),
           ('DVMeterBar','texturebg'):('cb1-bar.png','2,0,2,0'),
           ('DVMeterBar','midtexture'):('cb1-bar.png','2,0,2,0')}
  rounded['DVProcessPanel','texture']=('cb1-switch-panel.png','30')
  seen=[]
  hint=[]
  # The playback-mode chooser is a separate dialog, outside the information panel.
  for include in panel.findall('./include'):
   if include.get('name','').startswith('CB1PlaybackMode'):continue
   for node in include.iter():
    for color in (node.get('colordiffuse'), node.get('value') if node.tag=='param' and node.get('name') in ('fill','color','labelcolor') else None, node.get('default') if node.tag=='param' and node.get('name') in ('fill','color','labelcolor') else None, node.text if node.tag=='textcolor' else None):
     if color and not color.startswith('$'):
      self.assertTrue(color.startswith('FF'),(include.get('name'),color))
    if node.tag in ('texture','texturebg','midtexture') and node.text:
     key=(include.get('name'),node.tag)
     if key==('DVAnalyzerHint','texture') and node.text.endswith('/cb1-card.png'):
      hint.append(node.get('border'))
     elif key in rounded:
      asset,border=rounded[key]
      self.assertEqual(node.text,'special://xbmc/media/'+asset)
      self.assertEqual(node.get('border'),border)
      seen.append(key)
     else:self.assertEqual(node.text,'special://xbmc/media/cb1-white.png')
   self.assertFalse(include.findall('.//animation'))
  self.assertEqual(hint,['16'])
  self.assertEqual(sorted(seen),sorted(rounded))
 def test_column_and_section_titles_are_white(self):
  panel=ET.parse(PANEL)
  for name in ('DVColumnHeading','DVSection'):
   self.assertEqual(panel.findtext(f'./include[@name="{name}"]//control[@type="label"]/textcolor'),'FFFFFFFF')
 def test_all_data_rows_use_the_same_caption_and_value_colours(self):
  panel=ET.parse(PANEL)
  template=panel.find('./include[@name="DVInfoRow"]')
  controls={c.findtext('label'):c.findtext('textcolor') for c in template.iter('control') if c.get('type')=='label'}
  self.assertEqual(controls,{'$PARAM[label]':'FFAFC2BE','$PARAM[value]':'FFF3F8F6'})
  for row in panel.findall('.//include[@content="DVInfoRow"]'):
   label=row.find('./param[@name="label"]').get('value')
   with self.subTest(label=label):
    self.assertIsNone(row.find('./param[@name="labelcolor"]'))
    self.assertNotIn('[COLOR',label)
 def test_source_metadata_details_remain_applied_and_neutral(self):
  panel=english_panel(PANEL, TREE)
  layout=panel.find('./include[@name="DVProcessLayout"]')
  processing=layout.find('.//control[@id="$PARAM[col2]"]')
  sections=[include for include in panel.findall('.//include[@content="DVSection"]')
            if include.find('./param[@name="label"][@value="Source metadata"]') is not None]
  self.assertEqual(len(sections),1)
  heading=sections[0]
  self.assertIn(heading,list(processing))
  self.assertLess(list(processing).index(heading),list(processing).index(processing.find('./include[.="DVSourceMetadataFields"]')))
  self.assertLess(list(processing).index(heading),list(processing).index(processing.find('./include[.="DVStaticHDRFields"]')))
  visible=heading.find('./param[@name="visible"]').get('value')
  self.assertEqual(visible,'[$PARAM[dv] + $EXP[DVHasAppliedSourceMetadata]] | $EXP[DVHasStaticSourceMetadata]')
  for expression in ('DVHasAppliedSourceMetadata','DVHasStaticSourceMetadata'):
   self.assertIn(f'$EXP[{expression}]',visible)
   self.assertIsNotNone(panel.find(f'./expression[@name="{expression}"]'))
  usage=panel.find('./include[@name="DVUsageChips"]')
  for p in usage.findall('.//param[@name="color"]'):self.assertEqual(p.get('value'),'FFE6ECEE')
  for p in usage.findall('.//param[@name="fill"]'):self.assertEqual(p.get('value'),'FF2E3539')
if __name__=='__main__': unittest.main()
