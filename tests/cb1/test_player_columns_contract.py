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
  self.assertRegex(render,r'if \(!gfx\.SetClipRegion\(left, origin, width, rows\)\)\s+return;')
  self.assertIn('const int origin = top + height - rows;',render)
  labels=render[render.index('gfx.SetClipRegion('):render.index('gfx.RestoreClipRegion();')]
  self.assertIn('v.panel.heading.Render(',labels)
  self.assertIn('CGUITextLayout::DrawText(',labels)
  self.assertEqual(labels.count('return;'),1)
 def test_audio_and_video_use_the_same_analyzer_heading(self):
  source=(TREE/'xbmc/dialogs/VideoAnalyzerPanel.cpp').read_text()
  audio=function_body(source,'void Panel::Audio(')
  self.assertIn('heading.Update(Text(tabs[Objects]))',audio)
  self.assertIn('heading.GetTextWidth()',audio)
  self.assertNotIn('CB1.InfoHero',audio)
  self.assertIn('CGUITextLayout heading{g_fontManager.GetFont("CB1.AnalyzerTitle")',source)
 def test_native_o_handler_keeps_the_old_behavior(self):
  source=(TREE/'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
  start=source.index('bool CGUIDialogPlayerProcessInfo::OnAction(')
  body=source[source.index('{',start):].strip()
  for unwanted in ('ACTION_PAGE_UP','ACTION_PAGE_DOWN'):
   self.assertNotIn(unwanted,body)
  program=r'''
#include <cassert>
#include <initializer_list>
#include <memory>
#include <string_view>
namespace KODI::AUDIO::OMNIPHONY {
constexpr std::string_view Version(){return "0.8.0";}
}
constexpr int ACTION_PLAYBACK_MODE_MENU=13, ACTION_MOVE_UP=14, ACTION_MOVE_DOWN=15;
constexpr int ACTION_PLAYER_PROCESS_INFO=7, ACTION_SELECT_ITEM=8, ACTION_NAV_BACK=9;
constexpr int ACTION_PREVIOUS_MENU=10, ACTION_MOVE_LEFT=11, ACTION_MOVE_RIGHT=12;
struct CVideoAnalyzerPanel {
 int tab=0;
 bool expanded=false, layout=false;
 void Move(int step){if(expanded)layout=!layout;else tab+=step;}
 bool IsAudio() const{return tab==4;}
 void Select(bool audio,bool full){tab=audio?4:0;expanded=full;layout=false;}
};
struct CAction {int id;int GetID()const{return id;}};
struct CGUIDialog {virtual ~CGUIDialog()=default;virtual bool OnAction(const CAction&){return false;}};
struct CDVPlaybackModes {static inline bool enabled=false;static inline int shown=0;
 static bool MenuEnabled(){return enabled;}static bool ShowMenu(){++shown;return true;}};
struct CGUIDialogPlayerProcessInfo:CGUIDialog {
 int closed=0;bool force=false;
 struct Motion {int changes=0;void From(CGUIDialog&){++changes;}} m_motion;
 int toQuick=0;
 void TransitionToQuickSwitch(){++toQuick;}
 std::unique_ptr<CVideoAnalyzerPanel> m_analyzer;
 int m_nextRefresh=500;
 bool enhanced=false,visible=false;
 struct Value {bool flag;bool asBoolean() const{return flag;}};
 Value GetProperty(std::string_view key) const{return {key=="DV.Enhanced"?enhanced:expanded};}
 bool expanded=false;
 void SetProperty(std::string_view key,bool enabled){
  if(key=="DV.Analyzer") visible=enabled;
  if(key=="CB1.ExpandedAudio") expanded=enabled;
 }
 struct Panel {
  int top=0,height=0;
  void SetPosition(int x,int y){assert(x==32);top=y;}
  void SetHeight(int h){height=h;}
 } panel;
 Panel* GetControl(int id){assert(id==9602);return &panel;}
 bool IsActive() const{return true;}
 bool AudioScope() const AUDIO_BODY
 bool ExpandedScope() const EXPANDED_BODY
 bool ShowScope(bool analyzer,bool audio=false,bool expanded=false) SHOW_BODY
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
   assert(!dialog.OnAction({ACTION_MOVE_UP})&&!dialog.OnAction({ACTION_MOVE_DOWN}));
   assert(dialog.OnAction({ACTION_MOVE_RIGHT})&&dialog.m_analyzer->tab==1);
   assert(dialog.OnAction({ACTION_MOVE_LEFT})&&dialog.m_analyzer->tab==0);
   assert(dialog.OnAction({back})&&!dialog.visible&&!dialog.m_analyzer);
 }
 assert(dialog.m_motion.changes==6 && dialog.toQuick==0);
 assert(dialog.ShowScope(true,true)&&dialog.panel.top==780&&dialog.panel.height==276);
 assert(dialog.OnAction({ACTION_SELECT_ITEM})&&dialog.ExpandedScope());
 assert(dialog.panel.top==422&&dialog.panel.height==634);
 assert(dialog.OnAction({ACTION_MOVE_RIGHT})&&dialog.AudioScope()&&dialog.m_analyzer->layout);
 assert(!dialog.OnAction({ACTION_MOVE_UP})&&dialog.m_analyzer->layout);
 assert(dialog.OnAction({ACTION_MOVE_DOWN})&&dialog.AudioScope()&&!dialog.ExpandedScope());
 assert(!dialog.OnAction({ACTION_MOVE_DOWN})&&dialog.AudioScope());
 assert(dialog.OnAction({ACTION_MOVE_UP})&&dialog.ExpandedScope()&&!dialog.m_analyzer->layout);
 assert(dialog.OnAction({ACTION_SELECT_ITEM})&&!dialog.ExpandedScope()&&dialog.AudioScope());
 assert(dialog.OnAction({ACTION_MOVE_UP})&&dialog.ExpandedScope());
 assert(dialog.OnAction({ACTION_NAV_BACK})&&!dialog.ExpandedScope()&&dialog.AudioScope());
 assert(dialog.panel.top==780&&dialog.panel.height==276);
 assert(dialog.OnAction({ACTION_NAV_BACK})&&!dialog.m_analyzer);
 assert(dialog.closed==0&&CDVPlaybackModes::shown==0);
 assert(dialog.OnAction({7})&&dialog.closed==1&&!dialog.force);
 CDVPlaybackModes::enabled=true;
 assert(dialog.OnAction({7})&&dialog.closed==2&&dialog.force&&CDVPlaybackModes::shown==1);
 assert(dialog.toQuick==1);
 assert(dialog.OnAction({ACTION_PLAYBACK_MODE_MENU})&&dialog.toQuick==2&&dialog.force);
}
'''.replace('override BODY','override '+body).replace('\\n#include','\n#include')
  for key,method in [('AUDIO','AudioScope'),('EXPANDED','ExpandedScope'),('SHOW','ShowScope')]:
   program=program.replace(key+'_BODY',function_body(source,'bool CGUIDialogPlayerProcessInfo::'+method+'('))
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
  self.assertIn('surface->SetHeight(height);',source)
  self.assertIn('rule->SetHeight(std::max(0.0f, height - 148.0f));',source)
  self.assertIn('0, 20, FONT_STYLE_NORMAL',source)
  self.assertNotIn('list->SetHeight',source)
 def test_each_column_reserves_the_centered_divider_above_its_details(self):
  panel=ET.parse(PANEL)
  spacer=panel.find('./include[@name="DVColumnSpacer"]/definition/control')
  line=spacer.find('control[@type="image"]')
  self.assertEqual((line.findtext('width'),line.findtext('height')),('104','1'))
  self.assertEqual(line.find('texture').get('colordiffuse'),'CB1Track')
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
 def test_active_accent_retains_the_accepted_cb1_output_path(self):
  panel=english_panel(PANEL, TREE)
  for name in ('DVPanelMode','DVRenderMeterColor'):
   values=panel.find('./variable[@name="'+name+'"]').findall('value')
   active=values[0]
   self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.Transport))',active.get('condition',''))
   self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.Mode))',active.get('condition',''))
   colour='CB1Circuit' if name=='DVPanelMode' else 'CB1Accent'
   self.assertIn(colour,active.text)
   for inactive in values[1:]:
    self.assertNotIn(colour,inactive.text)
  # Unconfirmed modes inherit the neutral label, not a second accent.
  heading=panel.find('./include[@name="DVColumnHeading"]')
  self.assertEqual(heading.findtext(".//control[label='$PARAM[primary]']/textcolor"),'CB1Text')
  mode=panel.find('./variable[@name="DVPanelMode"]').findall('value')
  self.assertEqual(mode[0].text,'[COLOR CB1Circuit]$INFO[Window(playerprocessinfo).Property(DV.Mode)][/COLOR]')
  self.assertIn('!String.IsEmpty(Window(playerprocessinfo).Property(DV.Mode))',mode[1].get('condition',''))
  self.assertEqual(mode[1].text,'$INFO[Window(playerprocessinfo).Property(DV.Mode)]')
  self.assertEqual(mode[-1].text,'Kodi Default')
 def test_panel_has_no_translucent_surface_or_inherited_fade(self):
  panel=english_panel(PANEL, TREE)
  # The entire surface stays opaque while it moves.
  for name in ('DialogPlayerProcessInfo.xml', 'DialogPlaybackModes.xml'):
   dialog=ET.parse(PANEL.with_name(name))
   self.assertFalse(dialog.findall('./controls//animation'))
   motion=dialog.findall('./animation')
   self.assertEqual([a.get('type') for a in motion],['WindowOpen','WindowClose'])
   for anim,ms in zip(motion,('152','123')):
    self.assertEqual(anim.get('condition'),'!Skin.HasSetting(Abyss.Reduce)')
    self.assertEqual(anim.get('reversible'),'false')
    effects=anim.findall('effect')
    self.assertCountEqual([e.get('type') for e in effects],['slide','zoom'])
    self.assertTrue(all(e.get('time')==ms for e in effects))
    self.assertIsNone(anim.find("./effect[@type='fade']"))
  self.assertIsNotNone(panel.find("./include[@name='DVProcessPanel']/control[@id='9602']"))
  rounded={('DVProcessLayout','texture'):('cb1/$INFO[System.CB1PlayerPanel]','30'),
           ('DVMeters','texture'):('cb1-white.png',None),
           ('DVBlockChip','texture'):('cb1-chip.png','6'),
           ('DVMeterBar','texturebg'):('cb1-bar.png','2,0,2,0'),
           ('DVMeterBar','midtexture'):('cb1-bar.png','2,0,2,0')}
  rounded['DVProcessPanel','texture']=('cb1/$INFO[System.CB1PlayerPanel]','30')
  palettes={name: {n.get("name"):n.text for n in ET.parse(PANEL.with_name(name+".xml")).iter("color")}
            for name in ("Ink","Vert","Altair","Frost","Boreal")}
  seen=[]
  hint=[]
  audio=panel.find("./include[@name='DVProcessPanel']/control[visible='String.IsEqual(Window(playerprocessinfo).Property(DV.Analyzer),true) + String.IsEqual(Window(playerprocessinfo).Property(CB1.ExpandedAudio),true)']")
  self.assertIsNotNone(audio)
  self.assertEqual(audio.findtext('height'),'92')
  overlays=audio.findall('./control/texture')
  self.assertEqual([(t.text,t.get('border'),t.get('colordiffuse')) for t in overlays],[
     ('special://xbmc/media/cb1-omniphony-shade.png','30,0,30,0',None),
     ('special://xbmc/media/cb1-omniphony.png',None,'CB1Accent')])
  for overlay in overlays:
   self.assertTrue((PANEL.parent.parent / overlay.text.rsplit('/',1)[1]).is_file())
  # The playback-mode chooser is a separate dialog, outside the information panel.
  for include in panel.findall('./include'):
   if include.get('name','').startswith('CB1PlaybackMode'):continue
   for node in include.iter():
    for color in (node.get('colordiffuse'), node.get('value') if node.tag=='param' and node.get('name') in ('fill','color','labelcolor') else None, node.get('default') if node.tag=='param' and node.get('name') in ('fill','color','labelcolor') else None, node.text if node.tag=='textcolor' else None):
     if color and not color.startswith('$'):
      for name,roles in palettes.items():
       self.assertRegex(roles.get(color,color),'^FF[0-9A-F]{6}$',(name,include.get('name'),color))
    if node.tag in ('texture','texturebg','midtexture') and node.text:
     key=(include.get('name'),node.tag)
     if key==('DVAnalyzerHint','texture') and node.text.endswith('/cb1-card.png'):
      hint.append(node.get('border'))
     elif node in overlays:
      self.assertEqual(key,('DVProcessPanel','texture'))
     elif key == ('DVProcessLayout','texture') and node.text.endswith('/cb1-white.png'):
      self.assertEqual(node.get('colordiffuse'),'CB1Rule')
     elif key in rounded:
      asset,border=rounded[key]
      self.assertEqual(node.text,'special://xbmc/media/'+asset)
      for name in palettes:
       for style in ('flat', 'panel'):
        selected=asset.replace('$INFO[System.CB1PlayerPanel]',f'{name}/cb1-switch-{style}.png')
        self.assertTrue((PANEL.parent.parent / selected.replace('$INFO[System.CB1Palette]',name)).is_file())
      self.assertEqual(node.get('border'),border)
      seen.append(key)
     else:self.assertEqual(node.text,'special://xbmc/media/cb1-white.png')
   self.assertFalse(include.findall('.//animation'))
  self.assertEqual(hint,['16'])
  self.assertEqual(sorted(seen),sorted(rounded))
 def test_column_and_section_titles_stay_neutral(self):
  panel=ET.parse(PANEL)
  for name in ('DVColumnHeading','DVSection'):
   self.assertEqual(panel.findtext(f'./include[@name="{name}"]//control[@type="label"]/textcolor'),'FFEBEFF6')
 def test_all_data_rows_use_the_same_caption_and_value_colours(self):
  panel=ET.parse(PANEL)
  template=panel.find('./include[@name="DVInfoRow"]')
  controls={c.findtext('label'):c.findtext('textcolor') for c in template.iter('control') if c.get('type')=='label'}
  self.assertEqual(controls,{'$PARAM[label]':'CB1Muted','$PARAM[value]':'CB1Text'})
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
