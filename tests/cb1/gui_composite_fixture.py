"""Supply the shipped stereo helpers to extracted GLES compositor tests."""
from test_native_video_source import body


def stereo_helpers(source, *, clear=False):
    signatures = ['bool SplitStereo(CGraphicContext& context)']
    if clear:
        signatures.append('void ClearComposite(CGraphicContext& context)')
    return '\n'.join(signature + body(source, signature) for signature in signatures)
