"""Native Studio HTTP entrypoint is opt-in, authenticated, and limited to its own route."""
import unittest
from test_native_video_source import TREE, body

class StudioHTTP(unittest.TestCase):
    def test_p20_hlg_receipt_does_not_make_compatibility_editable(self):
        src = (TREE / "xbmc/network/httprequesthandler/HTTPStudioHandler.cpp").read_text()
        video = body(src, "Json StudioVideoInfo(")
        self.assertIn("withoutReceipt = info.profile == 20 && !output.flags && !output.stream", video)
        self.assertIn("if (!withoutReceipt &&", video)
        self.assertIn('input["readOnly"] = !output.flags || info.packedViews;', video)
        self.assertIn("latest.output.flags != output.flags", video)
        self.assertIn("latest.output.stream != output.stream", video)

    def test_dedicated_handler_and_auth(self):
        p=TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp'
        src=p.read_text()
        handle=body(src,'MHD_RESULT CHTTPStudioHandler::HandleRequest()')
        self.assertIn('Preflight(m_request)',handle)
        self.assertIn('Path=/cb1; HttpOnly; SameSite=Strict',body(src,'std::string StudioCookie('))
        self.assertIn('dvbridge.studio',src)
        self.assertIn('OriginMatches',src)
        self.assertIn('AllowedOperation',src)
        self.assertIn('DecodeRequestIdentifiers',src)
        self.assertIn('EncodeIdentifiers',src)
        self.assertIn('Cache-Control',src)
        self.assertIn('no-store',src)
        self.assertNotIn('CJSONRPC::MethodCall',src)
        network=(TREE/'xbmc/network/NetworkServices.cpp').read_text()
        self.assertIn('RegisterRequestHandler(&m_httpStudioHandler)',network)
        self.assertIn('UnregisterRequestHandler(&m_httpStudioHandler)',network)
    def test_display_target_replaces_calibration_shortcuts(self):
        native = (TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        settings = (TREE/'system/settings/settings.xml').read_text()
        self.assertIn('id="videoscreen.guicalibration" type="action" label="214"', settings)
        menu = body(native, 'void ShowOutputFormats()')
        self.assertIn('ShowDisplayTarget(*dialog, snapshot)', menu)
        profile = body(native, 'void ShowDisplayTarget(')
        self.assertIn('SaveDisplayTarget(snapshot,', profile)
        prompt = body(native, 'PeakPromptResult PromptHdr10ReferencePeak(uint64_t playbackSerial)\n')
        self.assertIn('SaveDisplayTarget(snapshot, target)', prompt)
        save = body(native, 'bool SaveDisplayTarget(')
        self.assertIn('StudioSettingsRequest', save)
        self.assertIn('{"op", "settingsApply"}', save)
        self.assertIn('{"expected", row["value"]}', save)
        self.assertIn('{"context", snapshot["context"]}', save)
        self.assertIn('StudioJson::array({peak, black, gamut, manual})', profile)
        self.assertIn('ShowDisplayTarget(*dialog, snapshot)', body(native, 'void CDVPlaybackModes::OnSettingAction('))
        self.assertIn('{"dvbridge.displaytargetlldv", useTVProfileForLldv}', native)
        studio = (TREE/'system/cb1-studio/studio.js').read_text()
        self.assertIn("api('settingsApply',{id:row.id,value,expected:row.value,context:snapshot.context})", studio)
        html = (TREE/'system/cb1-studio/index.html').read_text()
        display = html.split('<section id="display"', 1)[1].split('</section>', 1)[0]
        self.assertIn('id="display-target"', display)
        self.assertIn('Number($(\'display-target-gamut\').value),manual]', studio)
        self.assertIn("row.value||['',0,2,false]", studio)
        self.assertNotIn('id="open-video-calibration"', display)
        handler = (TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        self.assertNotIn('openVideoCalibration', handler)

    def test_assets_are_explicit(self):
        p=TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp'
        src=p.read_text(); self.assertIn('special://xbmc/system/cb1-studio/',src)
        install=(TREE/'cmake/installdata/common/common.txt').read_text()
        self.assertIn('system/cb1-studio/*',install)
        for n in ('index.html','studio.js','studio.css'):
            self.assertIn(n,src)

    def test_preflight_precedes_post_body_parser(self):
        src=(TREE/'xbmc/network/WebServer.cpp').read_text()
        handler=body(src,'MHD_RESULT CWebServer::HandlePartialRequest(')
        self.assertIn('if (!studio && !IsAuthenticated(request))',handler)
        self.assertIn('return AskForAuthentication(request)',handler)
        self.assertLess(handler.index('CHTTPStudioHandler::Preflight'),handler.index('SetupPostDataProcessing'))
        studio=(TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        preflight=body(studio,'int CHTTPStudioHandler::Preflight(')
        for guard in ('HasStudioSession','IsAuthenticated','OriginMatches','CONTENT_TYPE',
                      'CONTENT_LENGTH','dvbridge.studio','IsStudioAsset'):
            self.assertIn(guard,preflight)

    def test_logout_revokes_only_the_current_studio_session(self):
        src=(TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        preflight=body(src,'int CHTTPStudioHandler::Preflight(')
        self.assertIn('"/cb1/logout"',preflight)
        self.assertIn('request.method != POST',preflight)
        self.assertIn('OriginMatches',preflight)
        handler=body(src,'MHD_RESULT CHTTPStudioHandler::HandleRequest()')
        self.assertIn('LogoutStudio(m_request)',handler)
        self.assertIn('StudioCookie(m_request, "", 0)',handler)
        logout=body((TREE/'xbmc/network/WebServer.cpp').read_text(),'void CWebServer::LogoutStudio(')
        self.assertIn('std::erase_if(m_studioSessions',logout)
        self.assertIn('session.token == cookie',logout)
        self.assertNotIn('m_studioSessions.clear()',logout)

    def test_build_info_reads_running_build_without_a_path_parameter(self):
        src=(TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        dispatch=body(src,'Json Dispatch(')
        self.assertIn('op=="buildInfo"',dispatch)
        build=body(src,'Json BuildInfo()')
        for field in ('VERSION','VERSION_ID','BUILD_ID','DISTRO_ARCH','GetVersion','GetKernelVersionFull',
                      'cb1_engine_version','ExternalNScaleVersion'):
            self.assertIn(field,build)
        protocol=body((TREE/'xbmc/network/httprequesthandler/CB1StudioProtocol.h').read_text(),'inline bool DecodeRequestIdentifiers(')
        self.assertIn('op=="buildInfo"',protocol)
        self.assertIn('return request.size()==2',protocol)

    def test_player_commands_recheck_open_identity_on_native_owner(self):
        src=(TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        code=body(src,'Json PlaybackCommand(')
        self.assertIn('PlaybackOpenSerial()',code)
        self.assertIn('serial',code)
        self.assertIn('CanSeek()',code)
        self.assertIn('CanPause()',code)
        self.assertIn('SeekTime(',code)
        self.assertIn('SetAudioStream(',code)
        self.assertIn('SetSubtitle(',code)
        self.assertIn('TMSG_MEDIA_STOP',code)
        self.assertIn('studioOwnerQueue.Submit',src)
    def test_catalogue_exports_native_descriptors_and_capabilities(self):
        src=(TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        self.assertIn('ProcessingCapabilities(',src)
        self.assertIn('DESCRIPTORS',src)
        self.assertIn('requiresNonNeutral',src)
        self.assertIn('staticTweaks',src)
        self.assertIn('PLAYBACK_CHOICES',src)

    def test_native_studio_on_off_and_password_setup(self):
        src=(TREE/'xbmc/network/NetworkServices.cpp').read_text()
        self.assertIn('settingId == "dvbridge.studio"',src)
        self.assertIn('SetStudioLiveAccess(false)',src)
        self.assertIn('42708',src)
        self.assertIn('42709',src)
        strings=(TREE/'addons/resource.language.en_gb/resources/strings.po').read_text()
        self.assertIn('Set a password for CB1 Studio & Remote.',strings)
        xml=(TREE/'system/settings/settings.xml').read_text()
        self.assertIn('id="dvbridge.studio"',xml)

        self.assertIn('id="services.webserverpassword"',xml)
    def test_native_connection_controls_and_local_setup(self):
        import xml.etree.ElementTree as ET
        xml=ET.parse(TREE/'system/settings/settings.xml')
        studio=xml.find(".//setting[@id='dvbridge.studio']")
        group=next(g for g in xml.findall('.//group') if studio in list(g))
        rows=list(group); pos=rows.index(studio)
        self.assertEqual(studio.get('type'), 'boolean')
        self.assertEqual(studio.findtext('default'), 'false')
        self.assertEqual([r.get('id') for r in rows[pos:]],
                         ['dvbridge.studio','dvbridge.studiourl','dvbridge.remoteurl','dvbridge.studiopassword'])
        self.assertEqual([r.get('label') for r in rows[pos:]], ['42706', '42713', '42751', '42715'])
        for row in rows[pos+1:]:
            self.assertEqual(row.findtext('level'),'0')
            self.assertEqual(row.get('type'),'action')
            self.assertEqual(row.get('parent'),'dvbridge.studio')
            visible=row.find("./dependencies/dependency[@type='visible']")
            self.assertEqual(visible.get('setting'),'dvbridge.studio')
            self.assertEqual(visible.text,'true')
        src=(TREE/'xbmc/network/NetworkServices.cpp').read_text()
        activation=body(src,'bool CNetworkServices::ActivateStudio(')
        self.assertIn('HasAuthenticatedListener()',activation)
        self.assertIn('ReadStudioPassword',activation)
        self.assertIn('StartWebserver()',activation)
        self.assertIn('m_settings->Save()',activation)
        self.assertIn('rollback',activation)
        self.assertLess(activation.index('ReadStudioPassword'),activation.index('SetString'))
        self.assertIn('ShowAndGetNewPassword',src)
        self.assertNotIn('ShowAndVerifyNewPassword(',src)
        controls=(TREE/'xbmc/settings/windows/GUIControlSettings.cpp').read_text()
        toggle=body(controls,'bool CGUIControlRadioButtonSetting::OnClick(')
        self.assertIn('ActivateStudio()',toggle)
        self.assertIn('StudioConnectionLabel(',controls)
        action=body(src,'void CNetworkServices::OnSettingAction(')
        for setting in ('dvbridge.studiourl', 'dvbridge.remoteurl'):
            self.assertIn(setting, controls)
            self.assertIn(setting, action)
        self.assertIn('StudioConnectionLabel(',action)
        self.assertNotIn('WEBSERVERUSERNAME',action)
        self.assertNotIn('WEBSERVERPASSWORD',action)
        secrets=body(src,'void CNetworkServices::ChangeStudioPassword(')
        self.assertIn('ReadStudioPassword',secrets)
        self.assertIn('SETTING_SERVICES_WEBSERVERPASSWORD',secrets)
        self.assertIn('m_settings->Save()',secrets)
        web=(TREE/'xbmc/network/WebServer.cpp').read_text()
        self.assertIn('MHD_DAEMON_INFO_FLAGS',web)
        self.assertIn('AuthenticatedStudioURL',web)
        self.assertIn('HasAuthenticatedListener',web)
        self.assertIn('/cb1/',web)

if __name__=='__main__':unittest.main()
