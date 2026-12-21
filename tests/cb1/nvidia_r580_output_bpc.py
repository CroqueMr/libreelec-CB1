"""Compile actual patched NVKMS BPC getter and native dispatch without GPU."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "r580-source"
kms = root / 'src/nvidia-modeset'
kapi = (kms / 'kapi/src/nvkms-kapi.c').read_text()
attrs = (kms / 'src/nvkms-attributes.c').read_text()
native = (kms / 'src/nvkms.c').read_text()
types = (kms / 'include/nvkms-types.h').read_text()
header = (kms / 'kapi/include/nvkms-kapi-vsif.h').read_text()

def block(source, signature):
    start = source.index(signature)
    pos = source.index('{', start)
    depth = 1
    end = pos + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]

fixture = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#define TRUE true
#define FALSE false
#define ARRAY_LEN(x) (sizeof(x)/sizeof((x)[0]))
#define NV_INVALID_HEAD UINT32_MAX
#define NVKMS_MAX_HEADS_PER_DISP 4
#define NVKMS_CLIENT_KERNEL_SPACE 1
#define NVKMS_IOCTL_GET_DPY_ATTRIBUTE 1
typedef uint32_t NvU32, NVDpyId, NvKmsKapiDisplay, NvKmsDeviceHandle, NvKmsDispHandle;
typedef uintptr_t NvUPtr;
typedef uint64_t NvU64;
typedef int64_t NvS64;
typedef bool NvBool;
typedef struct { NvU32 activeDpys; } NVDispApiHeadStateEvoRec;
typedef struct {
    NVDispApiHeadStateEvoRec apiHeadState[NVKMS_MAX_HEADS_PER_DISP];
} NVDispEvoRec;
typedef struct {
    NvU32 apiHead;
    NVDpyId id;
    NVDispEvoRec *pDispEvo;
    struct { struct { NvU32 bpc, format, range; } color; } currentAttributes;
} NVDpyEvoRec;
typedef NVDpyEvoRec *NVDpyEvoPtr;
struct NvKmsPerOpen {
    int clientType;
    NVDpyEvoRec *dpy;
};
struct NvKmsKapiDevice {
    NvKmsDeviceHandle hKmsDevice;
    NvKmsDispHandle hKmsDisp;
    void *pKmsOpen;
    NvU32 dispIdx;
};
enum {
    NV_KMS_DPY_ATTRIBUTE_HEAD,
    NV_KMS_DPY_ATTRIBUTE_DPMS,
    NV_KMS_DPY_ATTRIBUTE_CURRENT_COLOR_BPC,
};
enum { NV_KMS_DPY_ATTRIBUTE_DPMS_ON };
enum { NV_KMS_DPY_ATTRIBUTE_COLOR_RANGE_FULL, NV_KMS_DPY_ATTRIBUTE_COLOR_RANGE_LIMITED };
enum { NV_KMS_DPY_ATTRIBUTE_CURRENT_COLOR_SPACE_RGB,
       NV_KMS_DPY_ATTRIBUTE_CURRENT_COLOR_SPACE_YCbCr422,
       NV_KMS_DPY_ATTRIBUTE_CURRENT_COLOR_SPACE_YCbCr444,
       NV_KMS_DPY_ATTRIBUTE_CURRENT_COLOR_SPACE_YCbCr420 };
enum { NV_KMS_DPY_ATTRIBUTE_CURRENT_COLOR_BPC_MAX = 10 };
enum { NV_KMS_ATTRIBUTE_TYPE_INTEGER, NV_KMS_ATTRIBUTE_TYPE_INTBITS };
struct NvKmsGetDpyAttributeParams {
    struct {
        NvKmsDeviceHandle deviceHandle;
        NvKmsDispHandle dispHandle;
        NVDpyId dpyId;
        NvU32 attribute;
    } request;
    struct { NvS64 value; } reply;
};
static NVDpyId nvNvU32ToDpyId(NvU32 id) { return id; }
static NvBool nvRmSetDpmsEvo(NVDpyEvoRec *dpy, NvS64 power) {
    (void)dpy; (void)power; return TRUE;
}
static NvBool GetColorBpcValidValues(const NVDpyEvoRec *dpy, void *reply) {
    (void)dpy; (void)reply; return TRUE;
}
static NVDpyEvoRec *GetPerOpenDpy(const struct NvKmsPerOpen *open,
                                NvKmsDeviceHandle dev, NvKmsDispHandle disp, NVDpyId id) {
    return dev == 1 && disp == 1 && open->dpy && open->dpy->id == id ? open->dpy : NULL;
}
static inline NvBool nvDpyIdListIsEmpty(NvU32 dpys) { return dpys == 0; }
static inline NvBool nvDpyIdIsInDpyIdList(NVDpyId id, NvU32 dpys) {
    return (id & dpys) != 0;
}
"""
fixture += '\n' + block(types, 'static inline NvBool nvApiHeadIsActive(')
fixture += '\n' + block(attrs, 'static NvBool GetHead(')
fixture += '\n' + block(attrs, 'static NvBool GetCurrentColorBpc(')
fixture += """
static const struct {
    NvBool (*set)(NVDpyEvoRec *, NvS64);
    NvBool (*get)(const NVDpyEvoRec *, NvS64 *);
    NvBool (*getValidValues)(const NVDpyEvoRec *, void *);
    NvU32 type;
} DpyAttributesDispatchTable[] = {
"""
for attribute in ('HEAD', 'DPMS', 'CURRENT_COLOR_BPC'):
    fixture += block(attrs, f'[NV_KMS_DPY_ATTRIBUTE_{attribute}] = ') + ',\n'
fixture += '};\n' + block(attrs, 'NvBool nvGetDpyAttributeEvo(')
fixture += '\n' + block(native, 'static NvBool GetDpyAttribute(')
fixture += '\n' + block(header, 'struct NvKmsKapiHdr10plusStatus') + ';\n'
fixture += next(line for line in header.splitlines() if line.startswith('#define NVKMS_IOCTL_KAPI_HDR10PLUS_STATUS')) + '\n'
query_name = 'NVKMS_IOCTL_KAPI_OUTPUT_BPC'
has_query = f'#define {query_name}' in header
if has_query:
    fixture += next(line for line in header.splitlines() if line.startswith(f'#define {query_name}')) + '\n'
    fixture += block(header, 'struct NvKmsKapiOutputBpc') + ';\n'
fixture += r"""
static NvBool fail_ioctl;
static NvU32 dpms_reads;
static NvBool nvkms_ioctl_from_kapi(void *pKmsOpen, NvU32 cmdOpaque,
                                    void *params, size_t paramSize) {
    struct NvKmsPerOpen *pOpen = pKmsOpen;
    NvU64 paramsAddress = (NvUPtr)params;
    (void)paramsAddress;
    if (fail_ioctl) return FALSE;
    if (cmdOpaque == NVKMS_IOCTL_KAPI_HDR10PLUS_STATUS) {
        struct NvKmsKapiHdr10plusStatus *p = params;
        if (paramSize != sizeof(*p)) return FALSE;
        p->status = 1; /* fixture: accepted native HDR10+ commit ledger */
        return TRUE;
    }
    if (cmdOpaque == NVKMS_IOCTL_GET_DPY_ATTRIBUTE) {
        struct NvKmsGetDpyAttributeParams *p = params;
        if (paramSize != sizeof(*p)) return FALSE;
        if (p->request.attribute == NV_KMS_DPY_ATTRIBUTE_DPMS) ++dpms_reads;
        return GetDpyAttribute(pOpen, p);
    }
"""
if has_query:
    fixture += block(native, f'if (cmdOpaque == {query_name})')
fixture += '\nreturn FALSE;\n}\n' + block(kapi, 'static NvU32 GetCurrentOutputBpc(') + '\n' + block(kapi, 'static NvU32 GetHdr10plusStatus(')
fixture += '\n' + block(kapi, 'static NvU32 GetCurrentOutputState(')
fixture += r"""
static unsigned checks, failures;
static void check(const char *name, NvU32 actual, NvU32 expected) {
    ++checks;
    printf("%s %s (got %u, expected %u)\n", actual == expected ? "PASS" : "FAIL", name, actual, expected);
    failures += actual != expected;
}
int main(void) {
    NVDispEvoRec disp = {0};
    NVDpyEvoRec dpy = {0};
    struct NvKmsPerOpen open = {NVKMS_CLIENT_KERNEL_SPACE, &dpy};
    struct NvKmsKapiDevice device = {1, 1, &open, 0};
    dpy.apiHead = 0;
    dpy.id = 1;
    dpy.pDispEvo = &disp;
    disp.apiHeadState[0].activeDpys = dpy.id;
    dpy.currentAttributes.color.bpc = 10;
    check("RGB full", GetCurrentOutputState(&device, 1, 0), 0x011020a1);
    dpy.currentAttributes.color.range = 1;
    dpy.currentAttributes.color.format = 1;
    check("422 limited", GetCurrentOutputState(&device, 1, 0), 0x011010a3);
    dpy.currentAttributes.color.format = 2;
    check("444 limited", GetCurrentOutputState(&device, 1, 0), 0x011010a2);
    dpy.currentAttributes.color.format = 3;
    check("420 limited", GetCurrentOutputState(&device, 1, 0), 0x011010a4);
    dpy.currentAttributes.color.format = 7;
    check("unknown format", GetCurrentOutputState(&device, 1, 0), 0);
    dpy.currentAttributes.color.format = 0;
    check("wrong active head", GetCurrentOutputState(&device, 1, 1), 0);

    check("accepted 10 bpc", GetCurrentOutputBpc(&device, 1, 0), 10);
    check("committed HDR10+ receipt", GetHdr10plusStatus(&device, 1, 0), 1);
    printf("Diagnostic: DPMS GET requests = %u\n", dpms_reads);
    for (NvU32 i = 0; i < 6; ++i) {
        const NvU32 depths[] = {6, 8, 12, 0, 9, 16};
        const NvU32 expected[] = {6, 8, 0, 0, 0, 0};
        dpy.currentAttributes.color.bpc = depths[i];
        check("known depth or unknown", GetCurrentOutputBpc(&device, 1, 0), expected[i]);
    }
    dpy.currentAttributes.color.bpc = 10;
    check("wrong display", GetCurrentOutputBpc(&device, 2, 0), 0);
    check("wrong head", GetCurrentOutputBpc(&device, 1, 1), 0);
    device.hKmsDisp = 2;
    check("wrong display handle", GetCurrentOutputBpc(&device, 1, 0), 0);
    device.hKmsDisp = 1;
    dpy.apiHead = NV_INVALID_HEAD;
    check("detached display (stale 10 bpc)", GetCurrentOutputBpc(&device, 1, 0), 0);
    check("invalid head requested", GetCurrentOutputBpc(&device, 1, NV_INVALID_HEAD), 0);
    dpy.apiHead = 0;
    disp.apiHeadState[0].activeDpys = 0;
    check("inactive native head (stale 10 bpc)", GetCurrentOutputBpc(&device, 1, 0), 0);
    disp.apiHeadState[0].activeDpys = 2;
    check("native head owned by different display", GetCurrentOutputBpc(&device, 1, 0), 0);
    disp.apiHeadState[0].activeDpys = dpy.id;
    check("null device", GetCurrentOutputBpc(NULL, 1, 0), 0);
    fail_ioctl = TRUE;
    check("ioctl failure", GetCurrentOutputBpc(&device, 1, 0), 0);
    check("receipt fault on ioctl failure", GetHdr10plusStatus(&device, 1, 0), 2);
    fail_ioctl = FALSE;
    open.clientType = 0;
    check("non-kernel client", GetCurrentOutputBpc(&device, 1, 0), 0);
    printf("%u/%u pass\n", checks - failures, checks);
    return failures ? 1 : 0;
}
"""
with tempfile.TemporaryDirectory() as temp:
    source = Path(temp) / 'check.c'
    exe = Path(temp) / 'check.exe'
    source.write_text(fixture)
    subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    str(source), '-o', str(exe)], check=True)
    sys.exit(subprocess.run([str(exe)]).returncode)
