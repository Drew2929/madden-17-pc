#!/usr/bin/env python3
"""Apply the Madden NFL 17 changes to an iss_pc checkout (port/ directory). Idempotent."""
import shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent / 'port-src' / 'port'
SRC = PORT / 'src'
MARK = 'Madden NFL 17'

def patch(path, anchor, addition, before=False, must=True):
    text = path.read_text(encoding='utf-8')
    if addition.strip() in text:
        print(f'  ok   {path.name}: already applied')
        return
    if anchor not in text:
        if must: sys.exit(f'ANCHOR NOT FOUND in {path}: {anchor[:60]!r}')
        print(f'  skip {path.name}: anchor missing'); return
    text = text.replace(anchor, (addition + anchor) if before else (anchor + addition), 1)
    path.write_text(text, encoding='utf-8')
    print(f'  done {path.name}')

print(f'Applying {MARK} changes to {PORT}')
assert (SRC / 'runtime.c').is_file(), f'not a port tree: {PORT}'
# Madden NFL 17 (step 26 prep): take the radio hook line back out so the earlier steps' anchors match;
# step 26 at the end puts it back.
_vk26 = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
_RADIO_LINE = '                if (s) TlgRadioGameplaySeen();   // Madden NFL 17, step 26: the field is on screen\n'
if _vk26.is_file() and _RADIO_LINE in _vk26.read_text(encoding='utf-8'):
    _vk26.write_text(_vk26.read_text(encoding='utf-8').replace(_RADIO_LINE, '', 1), encoding='utf-8')

# 1. New runtime file + dictionary (build.sh compiles src/runtime*.c).
shutil.copy(HERE / 'runtime_madden.c', SRC / 'runtime_madden.c'); print('  done runtime_madden.c')
shutil.copy(HERE / 'import_names_madden.inc', SRC / 'import_names_madden.inc')
patch(SRC / 'runtime.c', '#include "import_names.inc"\n', '#include "import_names_madden.inc"\n')

# 2. Resolver hook.
patch(SRC / 'runtime.h', 'uintptr_t runtime_infamous_resolve(const char *name);\n',
      'uintptr_t runtime_madden_resolve(const char *name);\n')
_rt = SRC / 'runtime.c'
_old_hook = ('    uintptr_t infamous = runtime_infamous_resolve(name);\n    if (infamous) return infamous;\n'
             '    uintptr_t madden = runtime_madden_resolve(name);\n    if (madden) return madden;\n')
if _old_hook in _rt.read_text(encoding='utf-8'):   # earlier placement (after infamous): move it before SaveData
    _rt.write_text(_rt.read_text(encoding='utf-8').replace(_old_hook, _old_hook.split('    uintptr_t madden')[0], 1), encoding='utf-8')
    print('  done runtime.c: old hook removed')
patch(SRC / 'runtime.c', '    uintptr_t save = runtime_savedata_resolve(name);\n',
      '    uintptr_t madden = runtime_madden_resolve(name);\n    if (madden) return madden;\n', before=True)

# 3. Threads: stack attrs + sched params.
patch(SRC / 'runtime_thread.c', 'uintptr_t runtime_thread_resolve(const char *name) {\n',
      (HERE / 'thread_madden_additions.c.inc').read_text() + '\n', before=True)
patch(SRC / 'runtime_thread.c', '        {"F+yfmduIBB8#libkernel",attr_set_stack_addr},\n',
      '        {"-quPa4SEJUw#libkernel",attr_get_stack_full}, {"Bvn74vj6oLo#libkernel",attr_set_stack_full},\n'
      '        {"P41kTWUS3EI#libkernel",thread_get_schedparam}, {"oIRFTjoILbg#libkernel",thread_set_schedparam},\n')

# 4. sce::Json: parser + getters.
patch(SRC / 'runtime_gr2_json.c', 'static const RuntimeExport exports[]={\n',
      (HERE / 'json_madden_additions.c.inc').read_text() + '\n', before=True)
patch(SRC / 'runtime_gr2_json.c', '    {"_ZNK3sce4Json6String5c_strEv",string_c_str},\n',
      '    /* Madden NFL 17 */\n'
      '    {"_ZN3sce4Json6Parser5parseERNS0_5ValueEPKcm",parser_parse},\n'
      '    {"_ZN3sce4Json5Value21setNullAccessCallBackEPFRKS1_NS0_9ValueTypeEPS2_PvES6_",value_set_null_access_cb},\n'
      '    {"_ZN3sce4Json5Value3setERKNS0_5ArrayE",value_set_array},\n'
      '    {"_ZNK3sce4Json5Value7getTypeEv",value_get_type},\n'
      '    {"_ZNK3sce4Json5Value10getIntegerEv",value_get_integer},\n'
      '    {"_ZNK3sce4Json5Value10getBooleanEv",value_get_boolean},\n'
      '    {"_ZNK3sce4Json5Value9getStringEv",value_get_string},\n'
      '    {"_ZNK3sce4Json5Value5countEv",value_count},\n'
      '    {"_ZNK3sce4Json5Value8getValueEm",value_at_index},\n'
      '    {"_ZNK3sce4Json5ValueixEm",value_at_index},\n'
      '    {"_ZNK3sce4Json5ValueixEPKc",value_at_key},\n'
      '    {"_ZNK3sce4Json6String4sizeEv",string_size},\n')
# 5. Link the game's own EAWebKit.prx (at the game root, not sce_module/) when TLG_MODULES names it.
def replace_once(path, old, new):
    text = path.read_text(encoding='utf-8')
    if new in text:
        print(f'  ok   {path.name}: already applied'); return
    if old not in text:
        sys.exit(f'ANCHOR NOT FOUND in {path}: {old[:60]!r}')
    path.write_text(text.replace(old, new, 1), encoding='utf-8'); print(f'  done {path.name}')
replace_once(PORT / 'scripts' / 'link_modules.py',
    "        m = module(game / 'sce_module' / filename)\n",
    "        if not (game / 'sce_module' / filename).is_file() and (game / filename).is_file():\n"
    "            m = module(game / filename)  # Madden NFL 17 ships EAWebKit.prx at the game root\n"
    "        else:\n"
    "            m = module(game / 'sce_module' / filename)\n")
replace_once(PORT / 'run.py',
    "        run_script('link_modules.py', game, '--out', out)\n",
    "        run_script('link_modules.py', game, '--out', out,\n"
    "                   *(['--modules', *env['TLG_MODULES'].split()] if env.get('TLG_MODULES') else []))\n")
# 6. PRX module_start codes: 0 = SCE_KERNEL_START_SUCCESS, 1 = SCE_KERNEL_START_NO_RESIDENT (also success);
#    EAWebKit.prx returns 1. Only 2 (SCE_KERNEL_START_FAILED) and other values are failures.
replace_once(PORT / 'src' / 'probe.c',
    '            if (result) fail("module initializer failed");\n',
    '            if (result!=0 && result!=1) fail("module initializer failed"); /* 1 = started, not resident (EAWebKit.prx) */\n')
# 7. Game-specific byte patches: patches/madden_17.xml is compiled for a game without a built-in
#    patch profile (patches.py returns early otherwise). The xml is copied from madden-src.
shutil.copy(HERE / 'madden_patches.xml', PORT / 'patches' / 'madden_17.xml')
replace_once(PORT / 'scripts' / 'patches.py',
    "    if not profile:\n        write_patches(a.out,[])\n",
    "    madden=PATCHES_DIR/'madden_17.xml'\n"
    "    if not profile and madden.is_file() and title=='CUSA02095':\n"
    "        version=game_app_version(a.game_dir)\n"
    "        segments=eboot_segments((a.out/'eboot.elf').read_bytes())\n"
    "        names=selected_patches(madden,version,a.extra)\n"
    "        writes=compile_patches(madden,names,version,segments)\n"
    "        write_patches(a.out,writes)\n"
    "        print(f'Patches: {title}; {len(writes)} writes from {names or \"none\"} (madden_17.xml)')\n"
    "        return\n"
    "    if not profile:\n        write_patches(a.out,[])\n")
# 8. Reloadable linked modules (EAWebKit.prx is loaded/unloaded/loaded again by the game).
shutil.copy(HERE / 'runtime_reload.c', SRC / 'runtime_reload.c')
patch(SRC / 'runtime.h', 'uintptr_t runtime_madden_resolve(const char *name);\n',
      'void runtime_reload_register(unsigned index, unsigned char *image, uint64_t base, uint64_t size, uint64_t init,\n'
      '                             const uint64_t *seg_address, const uint64_t *seg_size, const uint64_t *seg_flags,\n'
      '                             uint64_t segments);\n'
      'int32_t runtime_reload_load(const char *path);\n'
      'int runtime_reload_unload(int32_t handle);\n')
replace_once(SRC / 'probe.c',
    '        for (uint64_t m=0;m<module_count;++m) {\n'
    '            printf("Starting linked module %" PRIu64 " at image offset 0x%" PRIx64 "; native bindings=%" PRIu64 "\\n",m,modules[m].init,nb);\n',
    '        {   /* Madden: snapshot every module\'s writable segments before it starts (runtime_reload.c) */\n'
    '            uint64_t *sa=calloc(ns?ns:1,sizeof *sa),*ss=calloc(ns?ns:1,sizeof *ss),*sf=calloc(ns?ns:1,sizeof *sf);\n'
    '            if (sa && ss && sf) {\n'
    '                for (uint64_t i=0;i<ns;++i) { sa[i]=segments[i].address; ss[i]=segments[i].size; sf[i]=segments[i].flags; }\n'
    '                for (uint64_t m=0;m<module_count;++m)\n'
    '                    runtime_reload_register((unsigned)m,image,modules[m].base,modules[m].size,modules[m].init,sa,ss,sf,ns);\n'
    '            }\n'
    '            free(sa); free(ss); free(sf);\n'
    '        }\n'
    '        for (uint64_t m=0;m<module_count;++m) {\n'
    '            printf("Starting linked module %" PRIu64 " at image offset 0x%" PRIx64 "; native bindings=%" PRIu64 "\\n",m,modules[m].init,nb);\n')
replace_once(SRC / 'runtime_gr2.c',
    '    static int32_t next_handle=0x100;\n',
    '    static int32_t next_handle=0x100;\n'
    '    {   int32_t linked=runtime_reload_load(path);   /* Madden: EAWebKit.prx reload (runtime_reload.c) */\n'
    '        if (linked) { if (result) *result=0; return linked; }\n'
    '    }\n')
replace_once(SRC / 'runtime_kernel.c',
    '    (void)args; (void)argp; (void)flags; (void)opt; (void)result;\n'
    '    printf("Runtime: sceKernelStopUnloadModule(%d): no such module\\n",handle);\n',
    '    (void)args; (void)argp; (void)flags; (void)opt; (void)result;\n'
    '    if (runtime_reload_unload(handle)) return 0;   /* Madden: linked module, reloadable */\n'
    '    printf("Runtime: sceKernelStopUnloadModule(%d): no such module\\n",handle);\n')
# 9. Indirect draws (Madden rain): the game's weather effects draw with indirect arguments the
#    port does not see the GPU write, so stale guest memory is drawn (black shards). Diagnostics
#    log the first untracked indirect draws; TLG_INDIRECT_UNTRACKED=0 skips them all (test).
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "    const DrawIndirectParams params = {\n        .vertex_sgpr_offset = vertex_sgpr_offset,\n",
    "    // tlg (Madden NFL 17): indirect draws whose arguments are not GPU-written in the port's view.\n"
    "    if (count_address == 0 && stride >= 16 && max_count != 0 &&\n"
    "        !buffer_cache.IsRegionGpuModified(arg_address + offset, u64(stride) * max_count)) {\n"
    "        static const bool skip_untracked = [] {\n"
    "            const char* value = std::getenv(\"TLG_INDIRECT_UNTRACKED\");\n"
    "            return value && value[0] == '0';\n"
    "        }();\n"
    "        static std::atomic<u32> seen{0};\n"
    "        if (seen.fetch_add(1, std::memory_order_relaxed) < 24) {\n"
    "            std::array<u32, 5> args{};\n"
    "            memory->CopySparseMemory(arg_address + offset, reinterpret_cast<u8*>(args.data()), sizeof(args));\n"
    "            LOG_WARNING(Render, \"tlg: untracked indirect draw at {:#x} stride {} count {} indexed {}: {:#x} {:#x} {:#x} {:#x} {:#x}{}\",\n"
    "                        arg_address + offset, stride, max_count, is_indexed, args[0], args[1], args[2], args[3], args[4],\n"
    "                        skip_untracked ? \" (skipped)\" : \"\");\n"
    "        }\n"
    "        if (skip_untracked) {\n"
    "            return;\n"
    "        }\n"
    "    }\n"
    "    const DrawIndirectParams params = {\n        .vertex_sgpr_offset = vertex_sgpr_offset,\n")
# 10. Texture cache (Madden field): a render target that is one mip/slice of a texture requested
#     later was freed WITHOUT copying what the game drew into it (upstream shadPS4 behaviour), so
#     the field's painted levels came back blank or as stale memory. Copy it into the merged image
#     first. TLG_RT_MIP_COPY=0 restores the old behaviour; every case is logged (first 40).
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'texture_cache' / 'texture_cache.cpp',
    "                if (cache_image.binding.is_target) {\n"
    "                    cache_image.binding.needs_rebind = 1u;\n"
    "                    if (merged_image_id) {\n"
    "                        GetImage(merged_image_id).binding.is_target = 1u;\n"
    "                    }\n",
    "                if (cache_image.binding.is_target) {\n"
    "                    static const bool rt_mip_copy = [] {\n"
    "                        const char* v = std::getenv(\"TLG_RT_MIP_COPY\");\n"
    "                        return !(v && v[0] == '0');\n"
    "                    }();\n"
    "                    static std::atomic<u32> rt_mip_logs{0};\n"
    "                    if (rt_mip_logs.fetch_add(1, std::memory_order_relaxed) < 40) {\n"
    "                        std::printf(\"Madden RT mip: target %#llx %ux%u lv%u -> mip %d slice %d of %#llx %ux%u lv%u fmt %s; %s\\n\",\n"
    "                                    (unsigned long long)cache_image.info.guest_address, cache_image.info.size.width,\n"
    "                                    cache_image.info.size.height, cache_image.info.resources.levels, mip, slice,\n"
    "                                    (unsigned long long)image_info.guest_address, image_info.size.width,\n"
    "                                    image_info.size.height, image_info.resources.levels,\n"
    "                                    vk::to_string(image_info.pixel_format).c_str(),\n"
    "                                    !merged_image_id ? \"no merged image yet (lost)\" : rt_mip_copy ? \"copied\" : \"dropped (TLG_RT_MIP_COPY=0)\");\n"
    "                    }\n"
    "                    if (rt_mip_copy && merged_image_id) {\n"
    "                        runtime.CopyMip(&cache_image, &slot_images[merged_image_id], mip, slice);\n"
    "                    }\n"
    "                    cache_image.binding.needs_rebind = 1u;\n"
    "                    if (merged_image_id) {\n"
    "                        GetImage(merged_image_id).binding.is_target = 1u;\n"
    "                    }\n")
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'texture_cache' / 'texture_cache.cpp',
    "#include <filesystem>\n", "#include <filesystem>\n#include <atomic>\n#include <cstdio>\n#include <cstdlib>  // Madden RT mip copy\n")
# 11. Field texture recording: every large mipmapped image the game creates, samples or draws
#     into (mip level, binding, created or reused), first 300 distinct cases. TLG_MIP_TRACE=0 off.
_tc = PORT / 'gpu' / 'shadps4' / 'video_core' / 'texture_cache' / 'texture_cache.cpp'
replace_once(_tc,
    "    // Create and register a new image\n    if (!image_id) {\n        image_id = slot_images.insert(instance, runtime, slot_image_views, info);\n",
    "    bool madden_created = false;  // Madden mip trace\n"
    "    // Create and register a new image\n    if (!image_id) {\n        madden_created = true;\n        image_id = slot_images.insert(instance, runtime, slot_image_views, info);\n")
replace_once(_tc,
    "    Image& image = slot_images[image_id];\n    image.tick_accessed_last = scheduler.CurrentTick();\n    TouchImage(image);\n",
    "    Image& image = slot_images[image_id];\n    image.tick_accessed_last = scheduler.CurrentTick();\n    TouchImage(image);\n"
    "    {   // Madden mip trace (TLG_MIP_TRACE=0 off)\n"
    "        static const bool mip_trace = [] { const char* v = std::getenv(\"TLG_MIP_TRACE\"); return !(v && v[0] == '0'); }();\n"
    "        const auto& ii = image.info;\n"
    "        if (mip_trace && (ii.resources.levels > 1 || view_mip > 0) && ii.size.width >= 256) {\n"
    "            static std::mutex mt_lock; static std::unordered_set<u64> mt_seen; static u32 mt_count = 0;\n"
    "            const u64 key = ii.guest_address ^ (u64(u32(view_mip + 1)) << 52) ^ (u64(desc.type) << 58) ^ (u64(madden_created) << 63) ^ (u64(info.size.width) << 40);\n"
    "            std::scoped_lock lk{mt_lock};\n"
    "            if (mt_count < 300 && mt_seen.insert(key).second) {\n"
    "                ++mt_count;\n"
    "                std::printf(\"MipTrace: %s %s img %#llx %ux%u lv%u tile %u fmt %s | request %#llx %ux%u lv%u view_mip %d\\n\",\n"
    "                            madden_created ? \"NEW\" : \"hit\",\n"
    "                            desc.type == BindingType::Texture ? \"tex\" : desc.type == BindingType::Storage ? \"storage\" :\n"
    "                            desc.type == BindingType::RenderTarget ? \"RT\" : desc.type == BindingType::DepthTarget ? \"depth\" : \"other\",\n"
    "                            (unsigned long long)ii.guest_address, ii.size.width, ii.size.height, ii.resources.levels,\n"
    "                            u32(ii.tile_mode), vk::to_string(ii.pixel_format).c_str(),\n"
    "                            (unsigned long long)info.guest_address, info.size.width, info.size.height, info.resources.levels, view_mip);\n"
    "            }\n"
    "        }\n"
    "    }\n")
# 12a. Drop an older copy of the mip-chain trace block (it changed): re-inserted below.
import re as _re
_vr = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
_src = _vr.read_text(encoding='utf-8')
_old = _re.compile(r"        \{   // Madden mip-chain trace \(TLG_MIP_TRACE=0 off\)\n.*?\n        \}\n(?=        const Shader::MipStorageFallbackMode)", _re.S)
if 'mc_written_addrs' not in _src and _old.search(_src):
    _vr.write_text(_old.sub('', _src, count=1), encoding='utf-8'); print('  done vk_rasterizer.cpp: old mip-chain trace removed')
# 12. Field mip-chain recording: every binding of a mipmapped texture of 512+ px that a shader
#     writes, or of the Madden field texture: shader, base/last level, mip fallback (first 400).
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "        const Shader::MipStorageFallbackMode mip_fallback_mode = image_desc.mip_fallback_mode;\n",
    "        {   // Madden mip-chain trace (TLG_MIP_TRACE=0 off)\n"
    "            static const bool mc_trace = [] { const char* v = std::getenv(\"TLG_MIP_TRACE\"); return !(v && v[0] == '0'); }();\n"
    "            static std::mutex mc_lock; static std::unordered_set<u64> mc_seen; static std::unordered_set<u64> mc_written_addrs; static u32 mc_count = 0;\n"
    "            if (mc_trace) {\n"
    "                const bool mipgen = stage.pgm_hash == 0xa627baa0ULL;\n"
    "                std::scoped_lock lk{mc_lock};\n"
    "                if (mipgen && image_desc.is_written && tsharp.base_level > 0) mc_written_addrs.insert(tsharp.Address());\n"
    "                const bool consumer = !mipgen && mc_written_addrs.count(tsharp.Address()) != 0;\n"
    "                const bool show = consumer || (mipgen && (tsharp.base_level > 0 || image_desc.is_written)) ||\n"
    "                                  (image_desc.is_written && u32(tsharp.width) + 1 >= 512 && (tsharp.last_level > 0 || tsharp.base_level > 0));\n"
    "                const u64 k = tsharp.Address() ^ (u64(tsharp.base_level) << 56) ^ (u64(tsharp.last_level) << 60) ^\n"
    "                              (u64(image_desc.is_written) << 63) ^ (u64(image_index) << 52) ^ (stage.pgm_hash << 20) ^ (u64(tsharp.GetNumberFmt()) << 44);\n"
    "                if (show && mc_count < 800 && mc_seen.insert(k).second) {\n"
    "                    ++mc_count;\n"
    "                    std::printf(\"MipChain: %s shader %016llx img %u %s %#llx %ux%u base %u last %u fmt %u/%u tile %u pitch %u depth %u minlod %u\\n\",\n"
    "                                consumer ? \"CONSUMER\" : \"chain\", (unsigned long long)stage.pgm_hash, image_index,\n"
    "                                image_desc.is_written ? \"WRITE\" : \"read \", (unsigned long long)tsharp.Address(),\n"
    "                                u32(tsharp.width) + 1, u32(tsharp.height) + 1, u32(tsharp.base_level), u32(tsharp.last_level),\n"
    "                                u32(tsharp.GetDataFmt()), u32(tsharp.GetNumberFmt()), u32(tsharp.tiling_index), u32(tsharp.pitch) + 1,\n"
    "                                u32(tsharp.depth), u32(tsharp.min_lod));\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "        const Shader::MipStorageFallbackMode mip_fallback_mode = image_desc.mip_fallback_mode;\n")
# 13a. Drop an older copy of the mip-blit block (it changed): re-inserted below.
_vr = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
_src = _vr.read_text(encoding='utf-8')
_oldblit = _re.compile(r"    \{   // Madden NFL 17: mip chain compute -> blit.*?\n    \}\n(?=    mark\(\);\n    pipeline->BindResources)", _re.S)
if 'MaddenMipDirty' not in _src and _oldblit.search(_src):
    _vr.write_text(_oldblit.sub('', _src, count=1), encoding='utf-8'); print('  done vk_rasterizer.cpp: old mip-blit block removed')
# 13b. Drop older copies of the step-13 pieces (they changed): re-inserted below.
_src = _vr.read_text(encoding='utf-8')
if 'BC texture encoded on the GPU through a Uint view -> copy the blocks in. v13' not in _src:
    _n = 0
    for _pat in (r"// Madden NFL 17 \(apply_madden.py step 13\): textures whose mip chain.*?\n\}\n\n(?=void Rasterizer::BindTextures)",
                 r"            if \(!is_storage && .*?MaddenMipDirty\(.*?\n            \}\n(?=            auto& image_view = texture_cache\.FindTexture\(|            const auto binding = image\.binding;)",
                 r"            // Madden: after FindTexture, whose refresh uploads the stale guest mips first\.\n",
                 r"bool MaddenMipDirty\(unsigned long long address, bool set[^;]*\);  // Madden NFL 17, step 13[^\n]*\n",
                 r"bool MaddenMipKnown\(unsigned long long address\);  // Madden NFL 17, step 14\n",
                 r"            if \(FrameCapture::IsRecording\(\) && !is_storage .*?// Madden NFL 17 field dump.*?\n            \}\n(?=\n            // tlg: a proxied scene image)",
                 r"    \{   // Madden NFL 17: mip chain compute skipped, rebuilt at sampling time.*?\n    \}\n(?=    mark\(\);\n    pipeline->BindResources)"):
        _src, _k = _re.subn(_pat, '', _src, count=1, flags=_re.S); _n += _k
    if _n: _vr.write_text(_src, encoding='utf-8'); print(f'  done vk_rasterizer.cpp: {_n} old step-13 piece(s) removed')
# 13. Field mip chain (Madden): the game's compute shader a627baa0 builds every mip level of its
#     dynamic textures (the field) from the level above; in the port (and in stock shadPS4) the
#     result is noise. The dispatch is skipped and the texture is marked; when a shader later
#     samples that texture with its full mip chain, the levels are rebuilt from level 0 with
#     vkCmdBlitImage on that very image. TLG_MADDEN_MIP_BLIT=0 keeps the game's dispatch.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "    scheduler.EndRendering();\n    mark();\n    pipeline->BindResources(set_writes, set_write_index, push_data);\n",
    "    scheduler.EndRendering();\n"
    "    {   // Madden NFL 17: mip chain compute skipped, rebuilt at sampling time (apply_madden.py step 13)\n"
    "        static const bool mip_blit = [] { const char* v = std::getenv(\"TLG_MADDEN_MIP_BLIT\"); return !(v && v[0] == '0'); }();\n"
    "        if (mip_blit && cs.pgm_hash == 0xa627baa0ULL && cs.images.size() >= 2 && !cs.images[0].is_written && cs.images[1].is_written) {\n"
    "            const AmdGpu::Image dst_sharp = cs.images[1].GetSharp(cs);\n"
    "            // v11: only textures up to TLG_MADDEN_MIP_BLIT_MAXW wide (the grass); the 2048-wide field paint\n"
    "            // keeps the game's own mip shader (its alpha-aware mips feed the BC paint encode).\n"
    "            static const u32 blit_max_w = [] { const char* v = std::getenv(\"TLG_MADDEN_MIP_BLIT_MAXW\"); return v ? u32(std::atoi(v)) : 1024u; }();\n"
    "            if (dst_sharp.base_level > 0 && u32(dst_sharp.width) + 1 >= 256 && u32(dst_sharp.width) + 1 <= blit_max_w && dst_sharp.depth == 0) {\n"
    "                MaddenMipDirty(dst_sharp.Address(), true);\n"
    "                DebugState.IncDispatch();\n"
    "                scheduler.CountWork();\n"
    "                return;\n"
    "            }\n"
    "        }\n"
    "    }\n"
    "    mark();\n    pipeline->BindResources(set_writes, set_write_index, push_data);\n")
# the dirty set and the rebuild, as free functions before BindTextures
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "void Rasterizer::BindTextures(const Shader::Info& stage, const PreparedStage* prepared,\n",
    "// Madden NFL 17 (apply_madden.py step 13): textures whose mip chain the game computed with\n"
    "// shader a627baa0 since they were last rebuilt here.\n"
    "static std::mutex madden_mip_lock;\n"
    "struct MaddenMipState { unsigned dirty_gen = 0, done_gen = 0, done_levels = 0; };\n"
    "static std::unordered_map<u64, MaddenMipState> madden_mip_state;\n"
    "// set: the game's chain ran (a new generation). query (set=false): levels > 0 asks whether a\n"
    "// rebuild of that many levels is due; it is recorded as done when the answer is yes.\n"
    "bool MaddenMipDirty(unsigned long long address, bool set, unsigned levels) {\n"
    "    std::scoped_lock lk{madden_mip_lock};\n"
    "    auto& s = madden_mip_state[address];\n"
    "    if (set) { ++s.dirty_gen; return true; }\n"
    "    if (s.dirty_gen == 0) return false;\n"
    "    if (s.done_gen == s.dirty_gen && s.done_levels >= levels) return false;\n"
    "    s.done_gen = s.dirty_gen; s.done_levels = levels; return true;\n"
    "}\n"
    "bool MaddenMipKnown(unsigned long long address) {\n"
    "    std::scoped_lock lk{madden_mip_lock};\n"
    "    const auto it = madden_mip_state.find(address);\n"
    "    return it != madden_mip_state.end() && it->second.dirty_gen != 0;\n"
    "}\n"
    "\n"
    "void Rasterizer::BindTextures(const Shader::Info& stage, const PreparedStage* prepared,\n")
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "            auto& image_view = texture_cache.FindTexture(\n"
    "                image_id, desc, memo_entry ? &memo_entry->view_memo : nullptr, !on_helper);\n"
    "            const auto binding = image.binding;\n",
    "            auto& image_view = texture_cache.FindTexture(\n"
    "                image_id, desc, memo_entry ? &memo_entry->view_memo : nullptr, !on_helper);\n"
    "            // Madden: after FindTexture, whose refresh uploads the stale guest mips first.\n"
    "            if (!is_storage && image.info.props.is_block && image.info.size.depth == 1 && image.info.resources.layers == 1) {\n"
    "                // Madden NFL 17 (step 16): BC texture encoded on the GPU through a Uint view -> copy the blocks in. v13\n"
    "                auto* s = MaddenBcStoreFind(desc.info.guest_address);\n"
    "                if (s && s->bpb == 8 && (s->mask & 1u) && s->derived_gen != s->gen && image.info.resources.levels > 1 &&\n"
    "                    image.info.size.width == s->w0 * 4 && image.info.size.height == s->h0 * 4) {\n"
    "                    // Madden NFL 17 (step 21): far_lv levels made on the CPU from level 0, once per encode.\n"
    "                    const u32 levels = std::min<u32>(16, image.info.resources.levels);\n"
    "                    const u64 l0 = s->off[1];\n"
    "                    scheduler.EndRendering();\n"
    "                    const auto dl = runtime.GetStagingPool().Request(l0, VideoCore::MemoryType::HostCached, 16);\n"
    "                    scheduler.Record([src = s->buf->buffer, dst = dl.buffer->Handle(), off = dl.offset, l0](vk::CommandBuffer cmdbuf) {\n"
    "                        const vk::MemoryBarrier2 mb{.srcStageMask = vk::PipelineStageFlagBits2::eAllCommands, .srcAccessMask = vk::AccessFlagBits2::eMemoryWrite,\n"
    "                                                    .dstStageMask = vk::PipelineStageFlagBits2::eCopy, .dstAccessMask = vk::AccessFlagBits2::eTransferRead};\n"
    "                        cmdbuf.pipelineBarrier2(vk::DependencyInfo{.memoryBarrierCount = 1, .pMemoryBarriers = &mb});\n"
    "                        cmdbuf.copyBuffer(src, dst, vk::BufferCopy{0, off, l0});\n"
    "                    });\n"
    "                    scheduler.Finish();\n"
    "                    dl.Invalidate();\n"
    "                    std::vector<u8> far_lv;\n"
    "                    MaddenBc1Derive(dl.mapped, s->w0, s->h0, levels, s->off, far_lv);\n"
    "                    const auto up = runtime.GetStagingPool().Request(far_lv.size(), VideoCore::MemoryType::HostUncached, 16);\n"
    "                    std::memcpy(up.mapped, far_lv.data(), far_lv.size());\n"
    "                    up.Flush();\n"
    "                    scheduler.Record([src = up.buffer->Handle(), off = up.offset, dst = s->buf->buffer, at = s->off[1], n = u64(far_lv.size())](vk::CommandBuffer cmdbuf) {\n"
    "                        const vk::MemoryBarrier2 mb{.srcStageMask = vk::PipelineStageFlagBits2::eAllCommands, .srcAccessMask = vk::AccessFlagBits2::eMemoryRead | vk::AccessFlagBits2::eMemoryWrite,\n"
    "                                                    .dstStageMask = vk::PipelineStageFlagBits2::eCopy, .dstAccessMask = vk::AccessFlagBits2::eTransferWrite};\n"
    "                        cmdbuf.pipelineBarrier2(vk::DependencyInfo{.memoryBarrierCount = 1, .pMemoryBarriers = &mb});\n"
    "                        cmdbuf.copyBuffer(src, dst, vk::BufferCopy{off, at, n});\n"
    "                    });\n"
    "                    for (u32 k = 1; k < levels; ++k) s->mask |= 1u << k;\n"
    "                    s->derived_gen = ++s->gen;\n"
    "                    std::printf(\"Madden BC far_lv levels: %#llx %ux%u, levels 1..%u made from level 0\\n\",\n"
    "                                (unsigned long long)desc.info.guest_address, image.info.size.width, image.info.size.height, levels - 1);\n"
    "                }\n"
    "                if (s && s->mask && (s->applied_image != image_id.index || s->applied_gen != s->gen || madden_was_dirty)) {\n"
    "                    const u32 bpb = image.info.num_bits / 8;\n"
    "                    std::vector<vk::BufferImageCopy> regions;\n"
    "                    if (bpb == s->bpb && image.info.size.width == s->w0 * 4 && image.info.size.height == s->h0 * 4) {\n"
    "                        for (u32 k = 0; k < 16 && k < image.info.resources.levels; ++k) {\n"
    "                            if (!(s->mask & (1u << k))) continue;\n"
    "                            const u32 tw = std::max<u32>(1, image.info.size.width >> k), th = std::max<u32>(1, image.info.size.height >> k);\n"
    "                            const u32 bw = std::max<u32>(1, s->w0 >> k), bh = std::max<u32>(1, s->h0 >> k);\n"
    "                            regions.push_back(vk::BufferImageCopy{\n"
    "                                .bufferOffset = s->off[k], .bufferRowLength = bw * 4, .bufferImageHeight = bh * 4,\n"
    "                                .imageSubresource = {vk::ImageAspectFlagBits::eColor, k, 0, 1},\n"
    "                                .imageOffset = {0, 0, 0}, .imageExtent = {std::min(tw, bw * 4), std::min(th, bh * 4), 1}});\n"
    "                        }\n"
    "                    }\n"
    "                    if (!regions.empty()) {\n"
    "                        runtime.Transit(&image, vk::ImageLayout::eTransferDstOptimal, vk::PipelineStageFlagBits2::eCopy, vk::AccessFlagBits2::eTransferWrite);\n"
    "                        runtime.FlushBarriers();\n"
    "                        scheduler.Record([b = s->buf->buffer, img = image.GetImage(), regions](vk::CommandBuffer cmdbuf) {\n"
    "                            const vk::MemoryBarrier2 mb{.srcStageMask = vk::PipelineStageFlagBits2::eCopy, .srcAccessMask = vk::AccessFlagBits2::eTransferWrite,\n"
    "                                                        .dstStageMask = vk::PipelineStageFlagBits2::eCopy, .dstAccessMask = vk::AccessFlagBits2::eTransferRead};\n"
    "                            cmdbuf.pipelineBarrier2(vk::DependencyInfo{.memoryBarrierCount = 1, .pMemoryBarriers = &mb});\n"
    "                            cmdbuf.copyBufferToImage(b, img, vk::ImageLayout::eTransferDstOptimal, regions);\n"
    "                        });\n"
    "                        image.flags |= VideoCore::ImageFlagBits::GpuModified;\n"
    "                        image.flags &= ~VideoCore::ImageFlagBits::Dirty;\n"
    "                        s->applied_image = image_id.index;\n"
    "                        s->applied_gen = s->gen;\n"
    "                    }\n"
    "                    static std::atomic<u32> bc_diag{0};\n"
    "                    if (bc_diag.fetch_add(1, std::memory_order_relaxed) < 24)\n"
    "                        std::printf(\"Madden BC apply: %#llx %ux%u lv%u <- %zu saved level(s) (store %ux%u blocks, mask %#x)\\n\",\n"
    "                                    (unsigned long long)desc.info.guest_address, image.info.size.width, image.info.size.height,\n"
    "                                    image.info.resources.levels, regions.size(), s->w0, s->h0, s->mask);\n"
    "                }\n"
    "            }\n"
    "            if (!is_storage && stage.pgm_hash != 0xa627baa0ULL && image.info.resources.levels > 1 && desc.info.resources.levels > 1 &&\n"
    "                !image.info.props.is_depth && !image.info.props.is_block && image.info.size.depth == 1 && image.info.resources.layers == 1 &&\n"
    "                image.info.size.width >= 256 && MaddenMipDirty(desc.info.guest_address, false, image.info.resources.levels)) {\n"
    "                // Madden NFL 17: rebuild the mip chain the game's compute left as noise (step 13).\n"
    "                const u32 levels = image.info.resources.levels;\n"
    "                runtime.Transit(&image, vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eAllCommands,\n"
    "                                vk::AccessFlagBits2::eTransferRead | vk::AccessFlagBits2::eTransferWrite);\n"
    "                runtime.FlushBarriers();\n"
    "                const vk::Image vk_image = image.GetImage();\n"
    "                const u32 w0 = image.info.size.width, h0 = image.info.size.height, layers = image.info.resources.layers;\n"
    "                static const bool mip_test = [] { const char* v = std::getenv(\"TLG_MADDEN_MIP_TEST\"); return v && v[0] == '1'; }();\n"
    "                scheduler.Record([=](vk::CommandBuffer cmdbuf) {\n"
    "                    if (mip_test) {   // diagnostic: every rebuilt level solid green\n"
    "                        const vk::ClearColorValue green{std::array{0.0f, 1.0f, 0.0f, 1.0f}};\n"
    "                        const vk::ImageSubresourceRange all{vk::ImageAspectFlagBits::eColor, 1, levels - 1, 0, layers};\n"
    "                        cmdbuf.clearColorImage(vk_image, vk::ImageLayout::eGeneral, green, all);\n"
    "                        const vk::ImageMemoryBarrier2 done{\n"
    "                            .srcStageMask = vk::PipelineStageFlagBits2::eTransfer, .srcAccessMask = vk::AccessFlagBits2::eTransferWrite,\n"
    "                            .dstStageMask = vk::PipelineStageFlagBits2::eAllCommands, .dstAccessMask = vk::AccessFlagBits2::eMemoryRead | vk::AccessFlagBits2::eMemoryWrite,\n"
    "                            .oldLayout = vk::ImageLayout::eGeneral, .newLayout = vk::ImageLayout::eGeneral, .image = vk_image, .subresourceRange = all};\n"
    "                        cmdbuf.pipelineBarrier2(vk::DependencyInfo{.imageMemoryBarrierCount = 1, .pImageMemoryBarriers = &done});\n"
    "                        return;\n"
    "                    }\n"
    "                    for (u32 level = 1; level < levels; ++level) {\n"
    "                        const s32 sw = s32(std::max<u32>(1, w0 >> (level - 1))), sh = s32(std::max<u32>(1, h0 >> (level - 1)));\n"
    "                        const s32 dw = s32(std::max<u32>(1, w0 >> level)), dh = s32(std::max<u32>(1, h0 >> level));\n"
    "                        const vk::ImageBlit region{\n"
    "                            .srcSubresource = {vk::ImageAspectFlagBits::eColor, level - 1, 0, layers},\n"
    "                            .srcOffsets = std::array{vk::Offset3D{0, 0, 0}, vk::Offset3D{sw, sh, 1}},\n"
    "                            .dstSubresource = {vk::ImageAspectFlagBits::eColor, level, 0, layers},\n"
    "                            .dstOffsets = std::array{vk::Offset3D{0, 0, 0}, vk::Offset3D{dw, dh, 1}},\n"
    "                        };\n"
    "                        cmdbuf.blitImage(vk_image, vk::ImageLayout::eGeneral, vk_image, vk::ImageLayout::eGeneral, region, vk::Filter::eLinear);\n"
    "                        const vk::ImageMemoryBarrier2 next{\n"
    "                            .srcStageMask = vk::PipelineStageFlagBits2::eTransfer,\n"
    "                            .srcAccessMask = vk::AccessFlagBits2::eTransferWrite,\n"
    "                            .dstStageMask = vk::PipelineStageFlagBits2::eAllCommands,\n"
    "                            .dstAccessMask = vk::AccessFlagBits2::eMemoryRead | vk::AccessFlagBits2::eMemoryWrite,\n"
    "                            .oldLayout = vk::ImageLayout::eGeneral,\n"
    "                            .newLayout = vk::ImageLayout::eGeneral,\n"
    "                            .image = vk_image,\n"
    "                            .subresourceRange = {vk::ImageAspectFlagBits::eColor, level, 1, 0, layers},\n"
    "                        };\n"
    "                        cmdbuf.pipelineBarrier2(vk::DependencyInfo{.imageMemoryBarrierCount = 1, .pImageMemoryBarriers = &next});\n"
    "                    }\n"
    "                });\n"
    "                image.flags |= VideoCore::ImageFlagBits::GpuModified;\n"
    "                static std::atomic<u32> rebuilt{0};\n"
    "                if (rebuilt.fetch_add(1, std::memory_order_relaxed) < 16)\n"
    "                    std::printf(\"Madden mip rebuild: %#llx %ux%u, %u levels, for shader %016llx\\n\", (unsigned long long)desc.info.guest_address,\n"
    "                                w0, h0, levels, (unsigned long long)stage.pgm_hash);\n"
    "            }\n"
    "            const auto binding = image.binding;\n")
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "void Rasterizer::DispatchRecord(const ComputePipeline* pipeline) {\n",
    "bool MaddenMipDirty(unsigned long long address, bool set, unsigned levels = 0);  // Madden NFL 17, step 13 (defined before BindTextures)\n"
    "void Rasterizer::DispatchRecord(const ComputePipeline* pipeline) {\n")
# 14a. Drop an older copy of the step-14 dump block (it changed): re-inserted below.
_src = _vr.read_text(encoding='utf-8')
if 'field dump (apply_madden.py step 14)' in _src and 'field dump (apply_madden.py step 14) v5' not in _src:
    _src, _k = _re.subn(r"            if \(FrameCapture::IsRecording\(\) && !is_storage .*?// Madden NFL 17 field dump.*?\n            \}\n(?=\n            // tlg: a proxied scene image)", '', _src, count=1, flags=_re.S)
    _src = _src.replace("#include <filesystem>\n#include <format>  // Madden dump\n", "#include <filesystem>\n", 1)
    if _k: _vr.write_text(_src, encoding='utf-8'); print('  done vk_rasterizer.cpp: old step-14 dump removed')
# 14. Field texture dump (diagnostic, only while a frame capture records, TLG_DIAG_IMAGES not
#     needed): every mip level of every texture a draw samples alongside a Madden mip-chain
#     texture, written raw to <user>/captures/madden_dump/ for decoding on the side.
#     TLG_MADDEN_DUMP=0 turns it off.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "            const auto binding = image.binding;\n\n            // tlg: a proxied scene image sampled with normalized coordinates reads the proxy:\n",
    "            const auto binding = image.binding;\n"
    "            if (FrameCapture::IsRecording() && !is_storage && !image.info.props.is_depth && image.info.size.depth == 1) {\n"
    "                // Madden NFL 17 field dump (apply_madden.py step 14) v5\n"
    "                static const bool dump_on = [] { const char* v = std::getenv(\"TLG_MADDEN_DUMP\"); return !(v && v[0] == '0'); }();\n"
    "                bool field_pass = false;\n"
    "                for (u32 j = 0; j < stage.images.size() && !field_pass; ++j) {\n"
    "                    field_pass = MaddenMipKnown(stage.images[j].GetSharp(stage).Address());\n"
    "                }\n"
    "                static std::mutex dump_lock; static std::unordered_set<u64> dumped;\n"
    "                const u64 key = image.info.guest_address ^ (stage.pgm_hash << 16);\n"
    "                bool fresh = false;\n"
    "                static const bool dump_all = [] { const char* v = std::getenv(\"TLG_MADDEN_DUMP_ALL\"); return v && v[0] == '1'; }();\n"
    "                const bool big = image.info.resources.levels > 1 && u64(image.info.size.width) * image.info.size.height >= 512ull * 512ull;\n"
    "                const bool bc_target = MaddenBcKnown(image.info.guest_address);\n"
    "                if (dump_on && (field_pass || bc_target || (dump_all && big))) { std::scoped_lock lk{dump_lock}; fresh = (bc_target || dumped.size() < 300) && dumped.insert(key).second; }\n"
    "                if (fresh) {\n"
    "                    const auto fmt = image.info.pixel_format;\n"
    "                    const bool bc = image.info.props.is_block;\n"
    "                    const bool bc8 = fmt == vk::Format::eBc1RgbUnormBlock || fmt == vk::Format::eBc1RgbaUnormBlock ||\n"
    "                                     fmt == vk::Format::eBc1RgbSrgbBlock || fmt == vk::Format::eBc1RgbaSrgbBlock ||\n"
    "                                     fmt == vk::Format::eBc4UnormBlock || fmt == vk::Format::eBc4SnormBlock;\n"
    "                    const u32 bw = bc ? 4 : 1, bh = bc ? 4 : 1, bsize = bc ? (bc8 ? 8 : 16) : image.info.num_bits / 8;\n"
    "                    const char* cap = std::getenv(\"TLG_CAPTURE_DIR\"); const char* user = std::getenv(\"TLG_GPU_USER_DIR\");\n"
    "                    const auto dir = (cap && cap[0] ? std::filesystem::path(cap) : std::filesystem::path(user && user[0] ? user : \"user\") / \"captures\") / \"madden_dump\";\n"
    "                    std::error_code ec; std::filesystem::create_directories(dir, ec);\n"
    "                    for (u32 level = 0; level < image.info.resources.levels && bsize; ++level) {\n"
    "                        const u32 w = std::max<u32>(1, image.info.size.width >> level), h = std::max<u32>(1, image.info.size.height >> level);\n"
    "                        const u32 bx = (w + bw - 1) / bw, by = (h + bh - 1) / bh;\n"
    "                        const u64 size = u64(bx) * by * bsize;\n"
    "                        const auto download = runtime.GetStagingPool().Request(size, VideoCore::MemoryType::HostCached, 16);\n"
    "                        const vk::BufferImageCopy copy{\n"
    "                            .bufferOffset = download.offset, .bufferRowLength = bx * bw, .bufferImageHeight = by * bh,\n"
    "                            .imageSubresource = {vk::ImageAspectFlagBits::eColor, level, 0, 1},\n"
    "                            .imageOffset = {0, 0, 0}, .imageExtent = {w, h, 1}};\n"
    "                        runtime.DownloadImage(&image, download.buffer, std::span{&copy, 1});\n"
    "                        scheduler.Finish();\n"
    "                        download.Invalidate();\n"
    "                        char name[160];\n"
    "                        std::snprintf(name, sizeof(name), \"%016llx_%llx_s%u_%ux%u_L%u_%ux%u_f%d_b%ux%ux%u.raw\", (unsigned long long)stage.pgm_hash,\n"
    "                                      (unsigned long long)image.info.guest_address, binding_index, image.info.size.width, image.info.size.height,\n"
    "                                      level, w, h, int(fmt), bw, bh, bsize);\n"
    "                        const auto path = dir / name;\n"
    "                        if (FILE* fd = std::fopen(path.string().c_str(), \"wb\")) { std::fwrite(download.mapped, 1, size, fd); std::fclose(fd); }\n"
    "                    }\n"
    "                    std::printf(\"Madden dump: shader %016llx texture %#llx %ux%u, %u levels, format %s\\n\",\n"
    "                                (unsigned long long)stage.pgm_hash, (unsigned long long)image.info.guest_address,\n"
    "                                image.info.size.width, image.info.size.height, image.info.resources.levels, vk::to_string(fmt).c_str());\n"
    "                }\n"
    "            }\n"
    "\n            // tlg: a proxied scene image sampled with normalized coordinates reads the proxy:\n")
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "bool MaddenMipDirty(unsigned long long address, bool set, unsigned levels = 0);",
    "bool MaddenMipKnown(unsigned long long address);  // Madden NFL 17, step 14\n"
    "bool MaddenMipDirty(unsigned long long address, bool set, unsigned levels = 0);")
_src = _vr.read_text(encoding='utf-8')   # an earlier step-14 build included the format traits header: drop it
if "#include <vulkan/vulkan_format_traits.hpp>  // Madden dump (step 14)\n" in _src:
    _vr.write_text(_src.replace("#include <format>\n#include <vulkan/vulkan_format_traits.hpp>  // Madden dump (step 14)\n", "", 1), encoding='utf-8')
    print('  done vk_rasterizer.cpp: format traits include removed')
# 15a. Drop an older copy of the step-15 block (it changed): re-inserted below.
_fc = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_frame_capture.cpp'
_src = _fc.read_text(encoding='utf-8')
if 'apply_madden.py step 15' in _src and 'flip_boundaries' not in _src:
    _src, _k = _re.subn(r"    \{   // Madden NFL 17 \(apply_madden.py step 15\).*?\n        seen_flips = now_flips;\n    \}\n", '', _src, count=1, flags=_re.S)
    if _k: _fc.write_text(_src, encoding='utf-8'); print('  done vk_frame_capture.cpp: old step-15 block removed')
# 15. Frame capture boundary (Madden): the capture starts and ends at "a pass whose only color
#     target is a display buffer", which Madden's last pass is not, so an armed capture never
#     recorded. TLG_CAPTURE_ON_FLIP=1 also accepts the first pass after a flip as the boundary.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_frame_capture.cpp',
    "    display = display && targets.size() == 1;\n",
    "    display = display && targets.size() == 1;\n"
    "    {   // Madden NFL 17 (apply_madden.py step 15): the first pass after a flip is a boundary too\n"
    "        static const bool on_flip = [] { const char* v = std::getenv(\"TLG_CAPTURE_ON_FLIP\"); return v && v[0] == '1'; }();\n"
    "        static u64 seen_flips = 0;\n"
    "        const u64 now_flips = flips.load(std::memory_order_acquire);\n"
    "        static u32 flip_boundaries = 0;   // recording spans two flips: Madden draws past its flip\n"
    "        if (on_flip && now_flips != seen_flips && state.load(std::memory_order_relaxed) != Idle) {\n"
    "            if (state.load(std::memory_order_relaxed) == Armed) { flip_boundaries = 0; display = true; pass_open = false; }\n"
    "            else if (++flip_boundaries >= 2) { display = true; pass_open = false; }\n"
    "        } else if (on_flip && state.load(std::memory_order_relaxed) == Recording) {\n"
    "            display = false;   // only flips end the recording\n"
    "        }\n"
    "        seen_flips = now_flips;\n"
    "    }\n")
# 16a. Drop an older copy of the step-16 functions (they changed): re-inserted below.
_vr16 = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
_src = _vr16.read_text(encoding='utf-8')
if 'apply_madden.py step 16): BC1 written by compute' in _src and '// v8: the image each encode pass really wrote' not in _src:
    _src, _k = _re.subn(r"// Madden NFL 17 \(apply_madden\.py step 16\): BC1 written by compute.*?\n\}\n\n(?=// Madden NFL 17 \(apply_madden\.py step 13\)|void Rasterizer::BindTextures\()", '', _src, count=1, flags=_re.S)
    _src = _re.sub(r"void MaddenRecordBcEncode\(const AmdGpu::Image& src, const AmdGpu::Image& dst\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"bool MaddenRedirectTexture\(AmdGpu::Image& t\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"bool MaddenBcKnown\(unsigned long long address\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"void MaddenRecordBcWriter\(unsigned long long address, u32 level, u32 image_index\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"bool MaddenBcWriters\(unsigned long long address, std::array<u32, 16>\* writers, u32\* mask\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"bool MaddenBcTarget\(unsigned long long address, u32\* image_index, bool set\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"void MaddenRecordBcEncode\(const AmdGpu::Image& src, const AmdGpu::Image& dst, const Shader::ImageResource& dst_res\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _re.sub(r"bool MaddenBcBlocks\(unsigned long long address, AmdGpu::Image\* t, Shader::ImageResource\* res, unsigned\* top\);  // Madden NFL 17, step 16\n", '', _src)
    _src = _src.replace("MaddenRecordBcEncode(cs.images[0].GetSharp(cs), cs.images[1].GetSharp(cs));   // Madden NFL 17, step 16\n",
                        "MaddenRecordBcEncode(cs.images[0].GetSharp(cs), cs.images[1].GetSharp(cs), cs.images[1]);   // Madden NFL 17, step 16\n")
    if _k: _vr16.write_text(_src, encoding='utf-8'); print('  done vk_rasterizer.cpp: old step-16 functions removed')
# 16. Field BC1 redirect (Madden): the field texture is compressed to BC1 on the GPU every
#     frame: compute 1d4fa8bc reads the RGBA8 field (2048x4096) and writes BC1 blocks into memory
#     it binds as R16G16B16A16Uint (one texel per block); the field shaders then sample that memory
#     as Bc1 2048x4096. The port keeps the two views as separate images, so the BC1 texture shows
#     stale memory (black / noise). A texture that such a dispatch wrote is sampled from the
#     uncompressed RGBA8 source instead (same picture, all mips). TLG_MADDEN_BC_REDIRECT=0 off.
_vr16 = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
replace_once(_vr16,
    "// Madden NFL 17 (apply_madden.py step 13): textures whose mip chain",
    "// Madden NFL 17 (apply_madden.py step 16): BC1 written by compute -> sample its RGBA8 source.\n"
    "static std::mutex madden_bc_lock;\n"
    "static std::unordered_map<u64, AmdGpu::Image> madden_bc_source;\n"
    "struct MaddenBcBlocksState { AmdGpu::Image t{}; Shader::ImageResource res{}; unsigned top = 0, gen = 0, copied_gen = 0;\n"
    "                              std::array<u32, 16> writer{}; u32 writer_mask = 0; unsigned wgen = 0, wcopied = 0; };\n"
    "static std::unordered_map<u64, MaddenBcBlocksState> madden_bc_blocks;\n"
    "// v8: the image each encode pass really wrote (per mip level), for the copy into the BC texture.\n"
    "void MaddenRecordBcWriter(unsigned long long address, u32 level, u32 image_index) {\n"
    "    if (level >= 16) return;\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    auto& b = madden_bc_blocks[address];\n"
    "    b.writer[level] = image_index; b.writer_mask |= 1u << level; ++b.wgen;\n"
    "}\n"
    "bool MaddenBcWriters(unsigned long long address, std::array<u32, 16>* writers, u32* mask) {\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    const auto it = madden_bc_blocks.find(address);\n"
    "    if (it == madden_bc_blocks.end() || it->second.writer_mask == 0 || it->second.wcopied == it->second.wgen) return false;\n"
    "    it->second.wcopied = it->second.wgen;\n"
    "    *writers = it->second.writer; *mask = it->second.writer_mask;\n"
    "    return true;\n"
    "}\n"
    "// The BC texture image that the field samples (cache slot), so encodes copy straight into it.\n"
    "bool MaddenBcTarget(unsigned long long address, u32* image_index, bool set) {\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    static std::unordered_map<u64, u32> targets;\n"
    "    if (set) { targets[address] = *image_index; return true; }\n"
    "    const auto it = targets.find(address);\n"
    "    if (it == targets.end()) return false;\n"
    "    *image_index = it->second; return true;\n"
    "}\n"
    "// The block image (Uint view) the encode wrote, when a copy into the BC texture is due. v4\n"
    "bool MaddenBcBlocks(unsigned long long address, AmdGpu::Image* t, Shader::ImageResource* res, unsigned* top) {\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    const auto it = madden_bc_blocks.find(address);\n"
    "    if (it == madden_bc_blocks.end() || it->second.copied_gen == it->second.gen) return false;\n"
    "    static unsigned q = 0; if (q++ < 12) std::printf(\"Madden BC blocks: sampled %#llx, gen %u\\n\", address, it->second.gen);\n"
    "    it->second.copied_gen = it->second.gen;\n"
    "    *t = it->second.t; *res = it->second.res; *top = it->second.top;\n"
    "    return true;\n"
    "}\n"
    "bool MaddenBcKnown(unsigned long long address) {\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    return madden_bc_blocks.find(address) != madden_bc_blocks.end();\n"
    "}\n"
    "void MaddenRecordBcEncode(const AmdGpu::Image& src, const AmdGpu::Image& dst, const Shader::ImageResource& dst_res) {\n"
    "    if (dst.GetNumberFmt() == AmdGpu::NumberFormat::Uint && u32(dst.width) + 1 >= 64) {   // every encode pass: one mip level\n"
    "        std::scoped_lock lk{madden_bc_lock};\n"
    "        auto& b = madden_bc_blocks[dst.Address()];\n"
    "        if (b.gen == 0) std::printf(\"Madden BC blocks: %#llx (%ux%u blocks) will be copied into its BC texture\\n\",\n"
    "                                    (unsigned long long)dst.Address(), u32(dst.width) + 1, u32(dst.height) + 1);\n"
    "        b.t = dst; b.res = dst_res;\n"
    "        if (dst.base_level == 0 || b.copied_gen == b.gen) { if (dst.base_level == 0) b.top = 0; ++b.gen; }\n"
    "        b.top = std::max<unsigned>(b.top, unsigned(dst.base_level));\n"
    "    }\n"
    "    // v3. The shader runs in two kinds of passes: equal-size copies (non-integer target: the\n"
    "    // field, also video frames and other images) and BC encodes (Uint target, one texel per\n"
    "    // 4x4 block) that read an intermediate. An encode is paired with the last copied full-size\n"
    "    // image whose size is exactly 4x the block grid; the BC texture is sampled from that image.\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    static AmdGpu::Image last_full{}; static bool have_full = false;\n"
    "    if (dst.GetNumberFmt() != AmdGpu::NumberFormat::Uint) {\n"
    "        if (src.width == dst.width && src.height == dst.height && u32(src.width) + 1 >= 256) { last_full = src; have_full = true; }\n"
    "        return;\n"
    "    }\n"
    "    if (!have_full || u32(last_full.width) + 1 != 4 * (u32(dst.width) + 1) || u32(last_full.height) + 1 != 4 * (u32(dst.height) + 1)) {\n"
    "        return;\n"
    "    }\n"
    "    const AmdGpu::Image& full = last_full;\n"
    "    const bool fresh = madden_bc_source.find(dst.Address()) == madden_bc_source.end();\n"
    "    madden_bc_source[dst.Address()] = full;\n"
    "    if (fresh) std::printf(\"Madden BC redirect: %#llx (BC blocks %ux%u) <- source %#llx %ux%u\\n\", (unsigned long long)dst.Address(),\n"
    "                           u32(dst.width) + 1, u32(dst.height) + 1, (unsigned long long)full.Address(), u32(full.width) + 1, u32(full.height) + 1);\n"
    "}\n"
    "bool MaddenRedirectTexture(AmdGpu::Image& t) {\n"
    "    static const bool on = [] { const char* v = std::getenv(\"TLG_MADDEN_BC_REDIRECT\"); return v && v[0] == '1'; }();   // off: the BC copy is used\n"
    "    if (!on) return false;\n"
    "    std::scoped_lock lk{madden_bc_lock};\n"
    "    const auto it = madden_bc_source.find(t.Address());\n"
    "    if (it == madden_bc_source.end()) return false;\n"
    "    AmdGpu::Image s = it->second;\n"
    "    if (s.width != t.width || s.height != t.height) return false;   // only the full-size texture view\n"
    "    s.base_level = t.base_level; s.last_level = t.last_level;\n"
    "    s.dst_sel_x = t.dst_sel_x; s.dst_sel_y = t.dst_sel_y; s.dst_sel_z = t.dst_sel_z; s.dst_sel_w = t.dst_sel_w;\n"
    "    s.min_lod = t.min_lod;\n"
    "    t = s;\n"
    "    return true;\n"
    "}\n"
    "\n"
    "// Madden NFL 17 (apply_madden.py step 13): textures whose mip chain")
replace_once(_vr16,
    "    if (upscaler->Enabled()) {\n        upscaler->OnDispatch(cs.pgm_hash);\n    }\n",
    "    if (cs.pgm_hash == 0x1d4fa8bcULL && cs.images.size() >= 2 && !cs.images[0].is_written && cs.images[1].is_written) {\n"
    "        MaddenRecordBcEncode(cs.images[0].GetSharp(cs), cs.images[1].GetSharp(cs), cs.images[1]);   // Madden NFL 17, step 16\n"
    "    }\n"
    "    if (upscaler->Enabled()) {\n        upscaler->OnDispatch(cs.pgm_hash);\n    }\n")
_s16 = _vr16.read_text(encoding='utf-8')
_old16 = "        const auto tsharp =\n            prepared ? prepared->image_sharps[image_index] : image_desc.GetSharp(stage);\n"
_new16 = ("        auto tsharp_madden =\n            prepared ? prepared->image_sharps[image_index] : image_desc.GetSharp(stage);\n"
          "        MaddenRedirectTexture(tsharp_madden);   // Madden NFL 17, step 16\n"
          "        const auto tsharp = tsharp_madden;\n")
_v1_16 = ("        auto tsharp =\n            prepared ? prepared->image_sharps[image_index] : image_desc.GetSharp(stage);\n"
          "        MaddenRedirectTexture(tsharp);   // Madden NFL 17, step 16\n")
if _v1_16 in _s16:   # first version (non-const tsharp) -> current
    _s16 = _s16.replace(_v1_16, _new16); _vr16.write_text(_s16, encoding='utf-8'); print('  done vk_rasterizer.cpp: texture redirect updated')
if _old16 in _s16:
    _vr16.write_text(_s16.replace(_old16, _new16), encoding='utf-8'); print(f'  done vk_rasterizer.cpp: texture redirect in {_s16.count(_old16)} binding loop(s)')
elif _s16.count(_new16) == 2:
    print('  ok   vk_rasterizer.cpp: texture redirect already applied')
else:
    sys.exit('ANCHOR NOT FOUND: texture binding loops (step 16)')
replace_once(_vr16,
    "bool MaddenMipKnown(unsigned long long address);  // Madden NFL 17, step 14\n",
    "void MaddenRecordBcEncode(const AmdGpu::Image& src, const AmdGpu::Image& dst, const Shader::ImageResource& dst_res);  // Madden NFL 17, step 16\n"
    "bool MaddenBcBlocks(unsigned long long address, AmdGpu::Image* t, Shader::ImageResource* res, unsigned* top);  // Madden NFL 17, step 16\n"
    "bool MaddenRedirectTexture(AmdGpu::Image& t);  // Madden NFL 17, step 16\n"
    "bool MaddenBcKnown(unsigned long long address);  // Madden NFL 17, step 16\n"
    "void MaddenRecordBcWriter(unsigned long long address, u32 level, u32 image_index);  // Madden NFL 17, step 16\n"
    "bool MaddenBcWriters(unsigned long long address, std::array<u32, 16>* writers, u32* mask);  // Madden NFL 17, step 16\n"
    "bool MaddenBcTarget(unsigned long long address, u32* image_index, bool set);  // Madden NFL 17, step 16\n"
    "bool MaddenMipKnown(unsigned long long address);  // Madden NFL 17, step 14\n")
# 17. Record the image each BC-encode pass wrote (needs bound_images after binding).
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "    scheduler.EndRendering();\n    {   // Madden NFL 17: mip chain compute skipped",
    "    if (cs.pgm_hash == 0x1d4fa8bcULL && cs.images.size() >= 2 && bound_images.size() >= 2 && bound_images[1] &&\n"
    "        cs.images[1].is_written) {   // Madden NFL 17, step 17: which image this encode pass wrote\n"
    "        const AmdGpu::Image wt = cs.images[1].GetSharp(cs);\n"
    "        if (wt.GetNumberFmt() == AmdGpu::NumberFormat::Uint && MaddenBcKnown(wt.Address()) &&\n"
    "            texture_cache.GetImage(bound_images[1]).info.guest_address == wt.Address()) {\n"
    "            MaddenRecordBcWriter(wt.Address(), u32(wt.base_level), bound_images[1].index);\n"
    "        }\n"
    "    }\n"
    "    scheduler.EndRendering();\n    {   // Madden NFL 17: mip chain compute skipped")
# 18. TextureCache::IsImageAlive (slot still allocated)
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'texture_cache' / 'texture_cache.h',
    "    void DiagDumpImage(ImageId image_id, const char* tag);\n",
    "    void DiagDumpImage(ImageId image_id, const char* tag);\n"
    "    bool IsImageAlive(ImageId image_id) const { return image_id && slot_images.is_allocated(image_id); }  // Madden NFL 17\n")
# 19a. Remove an older step 19 block before (re)inserting it.
_vr19 = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
_s19 = _vr19.read_text(encoding='utf-8')
if 'step 19 v13: encoded BC level' not in _s19:
    _s19, _k19 = _re.subn(r"    if \(cs\.pgm_hash == 0x1d4fa8bcULL && cs\.images\.size\(\) >= 2 && bound_images\.size\(\) >= 2 && bound_images\[1\] &&\n        cs\.images\[1\]\.is_written\) \{   // Madden NFL 17, step 19.*?\n    \}\n(?=    ResetBindings\(true\);\n    scheduler\.KickRecording\(\);\n\})", '', _s19, count=1, flags=_re.S)
    if _k19:
        _s19 = _s19.replace("        }\n    }\n\n    ResetBindings(true);\n    scheduler.KickRecording();\n}", "        }\n    }\n\n    ResetBindings(true);\n    scheduler.KickRecording();\n}", 1)
        _vr19.write_text(_s19, encoding='utf-8'); print('  done vk_rasterizer.cpp: old step 19 removed')
# 19. Copy each encoded BC level into the BC texture right after the encode dispatch, while the
#     encode's own (short-lived) image is still alive.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "            texture_cache.DiagDumpImage(image_id, tag);\n        }\n    }\n\n    ResetBindings(true);\n    scheduler.KickRecording();\n}",
    "            texture_cache.DiagDumpImage(image_id, tag);\n        }\n    }\n\n"
    "    if (cs.pgm_hash == 0x1d4fa8bcULL && cs.images.size() >= 2 && bound_images.size() >= 2 && bound_images[1] &&\n"
    "        cs.images[1].is_written) {   // Madden NFL 17, step 19 v13: encoded BC level -> our own buffer\n"
    "        static const u32 madden_bc_minw = [] { const char* v = std::getenv(\"TLG_MADDEN_BC_MINW\"); return v ? u32(std::atoi(v)) : 512u; }();\n"
    "        const AmdGpu::Image wt = cs.images[1].GetSharp(cs);\n"
    "        const u64 addr = wt.Address();\n"
    "        const u32 k = u32(wt.base_level);\n"
    "        if (wt.GetNumberFmt() == AmdGpu::NumberFormat::Uint && MaddenBcKnown(addr) && k < 16) {\n"
    "            auto& u = texture_cache.GetImage(bound_images[1]);\n"
    "            const u32 bpb = u.info.num_bits / 8;\n"
    "            const char* what = \"skipped\";\n"
    "            if (u.info.guest_address == addr && !u.info.props.is_block && (bpb == 8 || bpb == 16) && u.info.resources.levels > k &&\n"
    "                u.info.size.width >= madden_bc_minw) {   // v12: TLG_MADDEN_BC_MINW (blocks), default 512 = field paint only; 0 = uniform textures too\n"
    "                auto* s = MaddenBcStoreFor(instance, addr, u.info.size.width, u.info.size.height, bpb);\n"
    "                const u32 bw = std::max<u32>(1, u.info.size.width >> k), bh = std::max<u32>(1, u.info.size.height >> k);\n"
    "                const vk::BufferImageCopy c{.bufferOffset = s->off[k], .bufferRowLength = 0, .bufferImageHeight = 0,\n"
    "                                            .imageSubresource = {vk::ImageAspectFlagBits::eColor, k, 0, 1},\n"
    "                                            .imageOffset = {0, 0, 0}, .imageExtent = {bw, bh, 1}};\n"
    "                runtime.Transit(&u, vk::ImageLayout::eTransferSrcOptimal, vk::PipelineStageFlagBits2::eCopy, vk::AccessFlagBits2::eTransferRead);\n"
    "                runtime.FlushBarriers();\n"
    "                scheduler.Record([img = u.GetImage(), b = s->buf->buffer, c](vk::CommandBuffer cmdbuf) {\n"
    "                    cmdbuf.copyImageToBuffer(img, vk::ImageLayout::eTransferSrcOptimal, b, c);\n"
    "                });\n"
    "                s->mask |= 1u << k;\n"
    "                ++s->gen;\n"
    "                what = \"saved\";\n"
    "            }\n"
    "            static std::atomic<u32> enc_diag{0};\n"
    "            if (enc_diag.fetch_add(1, std::memory_order_relaxed) < 40)\n"
    "                std::printf(\"Madden BC encode: %#llx lv%u -> %s (%ux%u levels %u, %u bytes/block)\\n\", (unsigned long long)addr, k, what,\n"
    "                            u.info.size.width, u.info.size.height, u.info.resources.levels, bpb);\n"
    "        }\n"
    "    }\n"
    "    ResetBindings(true);\n    scheduler.KickRecording();\n}")
# 20a. Drop an older copy of the step-20 store (it changed): re-inserted below.
_vr20 = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
_s20 = _vr20.read_text(encoding='utf-8')
if 'Madden NFL 17 (step 20): BC blocks' in _s20 and 'static void MaddenBc1Derive(' not in _s20:
    _s20, _k20 = _re.subn(r"// Madden NFL 17 \(step 20\): BC blocks.*?return it == madden_bc_store\.end\(\) \? nullptr : &it->second;\n\}\n", '', _s20, count=1, flags=_re.S)
    if _k20: _vr20.write_text(_s20, encoding='utf-8'); print('  done vk_rasterizer.cpp: old step-20 store removed')
# 20. Our own store for the encoded BC blocks + the dirty state before FindTexture.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "namespace Vulkan {\n",
    "namespace Vulkan {\n"
    "// Madden NFL 17 (step 20): BC blocks the game encodes on the GPU, kept in our own buffer\n"
    "// (the texture cache cannot keep the encode image and the BC texture alive together).\n"
    "struct MaddenBcStore {\n"
    "    std::unique_ptr<VideoCore::UniqueBuffer> buf;\n"
    "    u32 w0 = 0, h0 = 0, bpb = 0;\n"
    "    std::array<u64, 16> off{};\n"
    "    u32 mask = 0, gen = 0;\n"
    "    u32 applied_image = ~0u, applied_gen = 0;\n"
    "    u32 derived_gen = 0;   // step 21\n"
    "};\n"
    "static std::unordered_map<u64, MaddenBcStore> madden_bc_store;\n"
    "static std::vector<std::unique_ptr<VideoCore::UniqueBuffer>> madden_bc_retired;\n"
    "static MaddenBcStore* MaddenBcStoreFor(const Instance& instance, u64 addr, u32 w0, u32 h0, u32 bpb) {\n"
    "    auto& s = madden_bc_store[addr];\n"
    "    if (!s.buf || s.w0 != w0 || s.h0 != h0 || s.bpb != bpb) {\n"
    "        if (s.buf) madden_bc_retired.push_back(std::move(s.buf));   // the GPU may still use it\n"
    "        u64 total = 0;\n"
    "        for (u32 l = 0; l < 16; ++l) {\n"
    "            s.off[l] = total;\n"
    "            total += u64(std::max<u32>(1, w0 >> l)) * std::max<u32>(1, h0 >> l) * bpb;\n"
    "        }\n"
    "        vk::BufferCreateInfo ci{.size = total, .usage = vk::BufferUsageFlagBits::eTransferSrc | vk::BufferUsageFlagBits::eTransferDst};\n"
    "        s.buf = std::make_unique<VideoCore::UniqueBuffer>(instance.GetDevice(), instance.GetAllocator());\n"
    "        s.buf->Create(ci, VideoCore::MemoryType::DeviceLocal, nullptr);\n"
    "        s.w0 = w0; s.h0 = h0; s.bpb = bpb; s.mask = 0; ++s.gen;\n"
    "        std::printf(\"Madden BC store: %#llx %ux%u blocks, %llu bytes\\n\", (unsigned long long)addr, w0, h0, (unsigned long long)total);\n"
    "    }\n"
    "    return &s;\n"
    "}\n"
    "static MaddenBcStore* MaddenBcStoreFind(u64 addr) {\n"
    "    const auto it = madden_bc_store.find(addr);\n"
    "    return it == madden_bc_store.end() ? nullptr : &it->second;\n"
    "}\n"
    "// Madden NFL 17 (step 21): far mip levels of a BC1 texture, made on the CPU from level 0\n"
    "// (the game's own chain of per-level encodes comes out empty in the port).\n"
    "static void MaddenBc1Decode(const u8* blk, u8 out[16][4]) {\n"
    "    const u32 c0 = blk[0] | (blk[1] << 8), c1 = blk[2] | (blk[3] << 8);\n"
    "    int p[4][4];\n"
    "    const auto unpack = [](u32 c, int* o) { o[0] = ((c >> 11) & 31) * 255 / 31; o[1] = ((c >> 5) & 63) * 255 / 63; o[2] = (c & 31) * 255 / 31; o[3] = 255; };\n"
    "    unpack(c0, p[0]); unpack(c1, p[1]);\n"
    "    for (int i = 0; i < 3; ++i) {\n"
    "        if (c0 > c1) { p[2][i] = (2 * p[0][i] + p[1][i]) / 3; p[3][i] = (p[0][i] + 2 * p[1][i]) / 3; }\n"
    "        else { p[2][i] = (p[0][i] + p[1][i]) / 2; p[3][i] = 0; }\n"
    "    }\n"
    "    p[2][3] = 255; p[3][3] = c0 > c1 ? 255 : 0;\n"
    "    const u32 bits = blk[4] | (blk[5] << 8) | (blk[6] << 16) | (u32(blk[7]) << 24);\n"
    "    for (int t = 0; t < 16; ++t) { const int s = (bits >> (2 * t)) & 3; for (int i = 0; i < 4; ++i) out[t][i] = u8(p[s][i]); }\n"
    "}\n"
    "static void MaddenBc1Encode(const u8 px[16][4], u8* blk) {\n"
    "    int mn[3] = {255, 255, 255}, mx[3] = {0, 0, 0}; bool any_t = false, any_o = false;\n"
    "    for (int t = 0; t < 16; ++t) {\n"
    "        if (px[t][3] < 128) { any_t = true; continue; }\n"
    "        any_o = true;\n"
    "        for (int i = 0; i < 3; ++i) { mn[i] = std::min<int>(mn[i], px[t][i]); mx[i] = std::max<int>(mx[i], px[t][i]); }\n"
    "    }\n"
    "    if (!any_o) { blk[0] = blk[1] = blk[2] = blk[3] = 0; blk[4] = blk[5] = blk[6] = blk[7] = 0xff; return; }\n"
    "    const auto pack = [](const int* c) { return u32(((c[0] * 31 + 127) / 255) << 11 | ((c[1] * 63 + 127) / 255) << 5 | ((c[2] * 31 + 127) / 255)); };\n"
    "    u32 a = pack(mx), b = pack(mn);\n"
    "    if (any_t) { if (a > b) std::swap(a, b); }           // 3-colour mode: c0 <= c1, index 3 = transparent\n"
    "    else if (a < b) std::swap(a, b);                      // 4-colour mode: c0 > c1\n"
    "    else if (a == b) { /* flat block */ }\n"
    "    blk[0] = u8(a); blk[1] = u8(a >> 8); blk[2] = u8(b); blk[3] = u8(b >> 8);\n"
    "    int p[4][3];\n"
    "    const auto unpack = [](u32 c, int* o) { o[0] = ((c >> 11) & 31) * 255 / 31; o[1] = ((c >> 5) & 63) * 255 / 63; o[2] = (c & 31) * 255 / 31; };\n"
    "    unpack(a, p[0]); unpack(b, p[1]);\n"
    "    const bool four = a > b;\n"
    "    for (int i = 0; i < 3; ++i) {\n"
    "        p[2][i] = four ? (2 * p[0][i] + p[1][i]) / 3 : (p[0][i] + p[1][i]) / 2;\n"
    "        p[3][i] = four ? (p[0][i] + 2 * p[1][i]) / 3 : 0;\n"
    "    }\n"
    "    u32 bits = 0;\n"
    "    for (int t = 0; t < 16; ++t) {\n"
    "        int best = 0;\n"
    "        if (!four && px[t][3] < 128) best = 3;\n"
    "        else {\n"
    "            int bd = 1 << 30;\n"
    "            for (int s = 0; s < (four ? 4 : 3); ++s) {\n"
    "                const int d = (p[s][0] - px[t][0]) * (p[s][0] - px[t][0]) + (p[s][1] - px[t][1]) * (p[s][1] - px[t][1]) + (p[s][2] - px[t][2]) * (p[s][2] - px[t][2]);\n"
    "                if (d < bd) { bd = d; best = s; }\n"
    "            }\n"
    "        }\n"
    "        bits |= u32(best) << (2 * t);\n"
    "    }\n"
    "    blk[4] = u8(bits); blk[5] = u8(bits >> 8); blk[6] = u8(bits >> 16); blk[7] = u8(bits >> 24);\n"
    "}\n"
    "// level-0 blocks (bw0 x bh0) -> levels 1..levels-1, written at offsets off[k] - off[1] of out.\n"
    "static void MaddenBc1Derive(const u8* l0, u32 bw0, u32 bh0, u32 levels, const std::array<u64, 16>& off, std::vector<u8>& out) {\n"
    "    u32 w = bw0 * 4, h = bh0 * 4;\n"
    "    std::vector<u8> img(size_t(w) * h * 4);\n"
    "    for (u32 by = 0; by < bh0; ++by)\n"
    "        for (u32 bx = 0; bx < bw0; ++bx) {\n"
    "            u8 px[16][4]; MaddenBc1Decode(l0 + (size_t(by) * bw0 + bx) * 8, px);\n"
    "            for (int t = 0; t < 16; ++t) std::memcpy(&img[((size_t(by) * 4 + t / 4) * w + bx * 4 + t % 4) * 4], px[t], 4);\n"
    "        }\n"
    "    out.assign(off[levels] - off[1], 0);\n"
    "    for (u32 k = 1; k < levels; ++k) {\n"
    "        const u32 nw = std::max<u32>(1, w / 2), nh = std::max<u32>(1, h / 2);\n"
    "        std::vector<u8> nimg(size_t(nw) * nh * 4);\n"
    "        for (u32 y = 0; y < nh; ++y)\n"
    "            for (u32 x = 0; x < nw; ++x) {\n"
    "                int sum[3] = {0, 0, 0}, n = 0, cnt = 0;\n"
    "                for (u32 dy = 0; dy < 2; ++dy)\n"
    "                    for (u32 dx = 0; dx < 2; ++dx) {\n"
    "                        const u32 sx = std::min(w - 1, x * 2 + dx), sy = std::min(h - 1, y * 2 + dy);\n"
    "                        const u8* s = &img[(size_t(sy) * w + sx) * 4];\n"
    "                        ++cnt;\n"
    "                        if (s[3] >= 128) { for (int i = 0; i < 3; ++i) sum[i] += s[i]; ++n; }\n"
    "                    }\n"
    "                u8* d = &nimg[(size_t(y) * nw + x) * 4];\n"
    "                if (n * 2 >= cnt && n) { for (int i = 0; i < 3; ++i) d[i] = u8(sum[i] / n); d[3] = 255; }\n"
    "                else { d[0] = d[1] = d[2] = d[3] = 0; }\n"
    "            }\n"
    "        img.swap(nimg); w = nw; h = nh;\n"
    "        const u32 bw = std::max<u32>(1, bw0 >> k), bh = std::max<u32>(1, bh0 >> k);\n"
    "        u8* dst = &out[off[k] - off[1]];\n"
    "        for (u32 by = 0; by < bh; ++by)\n"
    "            for (u32 bx = 0; bx < bw; ++bx) {\n"
    "                u8 px[16][4];\n"
    "                for (int t = 0; t < 16; ++t) {\n"
    "                    const u32 x = std::min(w - 1, bx * 4 + t % 4), y = std::min(h - 1, by * 4 + t / 4);\n"
    "                    std::memcpy(px[t], &img[(size_t(y) * w + x) * 4], 4);\n"
    "                }\n"
    "                MaddenBc1Encode(px, dst + (size_t(by) * bw + bx) * 8);\n"
    "            }\n"
    "    }\n"
    "}\n"
    "\n")
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "            auto& image = texture_cache.GetImage(image_id);\n            auto& image_view = texture_cache.FindTexture(",
    "            auto& image = texture_cache.GetImage(image_id);\n"
    "            const bool madden_was_dirty = True(image.flags & VideoCore::ImageFlagBits::Dirty);  // Madden NFL 17, step 20\n"
    "            auto& image_view = texture_cache.FindTexture(")
# 22a. Drop the first version of the step-22 skip helper.
_s22 = (PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp').read_text(encoding='utf-8')
if 'static bool MaddenSkipDraw(' in _s22 and 'draw ranges d:A-B' not in _s22:
    _s22 = _re.sub(r"// Madden NFL 17 \(step 22\): TLG_SKIP_SHADERS.*?\n\}\n\n(?=void Rasterizer::Draw\()", '', _s22, count=1, flags=_re.S)
    _s22 = _s22.replace("    if (MaddenSkipDraw(pipeline)) {   // Madden NFL 17, step 22\n        return;\n    }\n", '')
    _s22 = _s22.replace("    if (MaddenSkipDraw(pipeline, true)) {   // Madden NFL 17, step 22\n        return;\n    }\n", '')
    (PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp').write_text(_s22, encoding='utf-8')
    print('  done vk_rasterizer.cpp: old step-22 helper removed')
# 22b. FrameCapture::FlipCount() for the per-frame draw index of step 22.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_frame_capture.h',
    "    static std::string LastResult();\n\nprivate:",
    "    static std::string LastResult();\n"
    "    static u64 FlipCount() { return flips.load(std::memory_order_acquire); }   // Madden NFL 17, step 22\n"
    "\nprivate:")
# 22. Diagnostic (Madden black players): TLG_SKIP_SHADERS=<file> lists shader hashes (hex, one per
#     line or space-separated); draws using any of them are skipped. Re-read every 250 ms, so a
#     paused frame can be bisected live. Needs TLG_DRAW_PIPE=0 for direct draws.
_vr22 = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
replace_once(_vr22,
    "void Rasterizer::Draw(bool is_indexed, u32 index_offset, const PreparedDraw* prepared) {\n",
    "// Madden NFL 17 (step 22): TLG_SKIP_SHADERS=<file>, draws with a listed shader hash are skipped;\n"
    "// draw ranges d:A-B skip draws A..B of each frame (direct and indirect, counted from the flip).\n"
    "static bool MaddenSkipDraw(const GraphicsPipeline* p, bool indirect = false, u32 count = 0) {\n"
    "    static const char* path = std::getenv(\"TLG_SKIP_SHADERS\");\n"
    "    if (!path || !p) return false;\n"
    "    static std::mutex m;\n"
    "    static std::vector<u64> list;\n"
    "    static std::vector<std::pair<u32, u32>> ranges;\n"
    "    static u64 last_flip = 0;\n"
    "    static u32 draw_index = 0, last_total = 0;\n"
    "    static std::chrono::steady_clock::time_point next{};\n"
    "    std::scoped_lock lk{m};\n"
    "    const auto now = std::chrono::steady_clock::now();\n"
    "    if (now >= next) {\n"
    "        next = now + std::chrono::milliseconds(250);\n"
    "        list.clear();\n"
    "        ranges.clear();\n"
    "        if (FILE* f = std::fopen(path, \"r\")) {\n"
    "            char buf[64];\n"
    "            while (std::fscanf(f, \"%63s\", buf) == 1) {\n"
    "                if (!std::strcmp(buf, \"indirect\")) list.push_back(~0ull);        // every indirect draw\n"
    "                else if (!std::strcmp(buf, \"direct\")) list.push_back(~1ull);     // every direct draw\n"
    "                else if (buf[0] == 'n' && buf[1] == ':') list.push_back((1ull << 62) | std::strtoull(buf + 2, nullptr, 10));   // index count\n"
    "                else if (buf[0] == 'd' && buf[1] == ':') {   // draw range A-B of each frame\n"
    "                    char* e = nullptr;\n"
    "                    const u32 lo = u32(std::strtoul(buf + 2, &e, 10));\n"
    "                    const u32 hi = (e && *e == '-') ? u32(std::strtoul(e + 1, nullptr, 10)) : lo;\n"
    "                    ranges.emplace_back(lo, hi);\n"
    "                }\n"
    "                else if (!std::strcmp(buf, \"count\")) std::printf(\"Madden draws last frame: %u\\n\", last_total);\n"
    "                else list.push_back(std::strtoull(buf, nullptr, 16));\n"
    "            }\n"
    "            std::fclose(f);\n"
    "        }\n"
    "    }\n"
    "    const u64 fl = FrameCapture::FlipCount();\n"
    "    if (fl != last_flip) { last_flip = fl; last_total = draw_index; draw_index = 0; }\n"
    "    const u32 di = draw_index++;\n"
    "    for (const auto& r : ranges) {\n"
    "        if (di >= r.first && di <= r.second) {\n"
    "            if (r.second - r.first < 4) {\n"
    "                const auto st = p->GetStages();\n"
    "                std::printf(\"Madden draw %u skipped: ps %08llx vs %08llx indices %u%s\\n\", di,\n"
    "                            (unsigned long long)(st.size() > 0 && st[0] ? st[0]->pgm_hash : 0),\n"
    "                            (unsigned long long)(st.size() > 3 && st[3] ? st[3]->pgm_hash : 0), count, indirect ? \" (indirect)\" : \"\");\n"
    "            }\n"
    "            return true;\n"
    "        }\n"
    "    }\n"
    "    if (list.empty()) return false;\n"
    "    if (std::find(list.begin(), list.end(), indirect ? ~0ull : ~1ull) != list.end()) return true;\n"
    "    if (count && std::find(list.begin(), list.end(), (1ull << 62) | count) != list.end()) return true;\n"
    "    for (const Shader::Info* st : p->GetStages()) {\n"
    "        if (st && std::find(list.begin(), list.end(), st->pgm_hash) != list.end()) return true;\n"
    "    }\n"
    "    return false;\n"
    "}\n"
    "\n"
    "void Rasterizer::Draw(bool is_indexed, u32 index_offset, const PreparedDraw* prepared) {\n")
replace_once(_vr22,
    "    if (!pipeline) {\n        return;\n    }\n    // tlg: TLG_SKIP_ADJACENCY=1",
    "    if (!pipeline) {\n        return;\n    }\n"
    "    if (MaddenSkipDraw(pipeline, false, Regs().num_indices)) {   // Madden NFL 17, step 22\n        return;\n    }\n"
    "    // tlg: TLG_SKIP_ADJACENCY=1")
replace_once(_vr22,
    "    if (!pipeline) {\n        return;\n    }\n    const IndirectDraw indirect = {arg_address + offset, count_address, stride, max_count};\n",
    "    if (!pipeline) {\n        return;\n    }\n"
    "    if (MaddenSkipDraw(pipeline, true)) {   // Madden NFL 17, step 22\n        return;\n    }\n"
    "    const IndirectDraw indirect = {arg_address + offset, count_address, stride, max_count};\n")
# 23. Diagnostic: vertex streams of chosen pixel shaders' draws in a frame capture (TLG_CAPTURE_VB_PS).
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "    // Object motion research: vertex streams of G-buffer draws.\n    if (FrameCapture::Active() && gbuffer_draw) {",
    "    // Madden NFL 17 (step 23): TLG_CAPTURE_VB_PS=<hex,...>: during a capture, the vertex streams of\n"
    "    // draws with these pixel shaders (addresses, cache state, first vertices).\n"
    "    if (FrameCapture::Active()) {\n"
    "        static const std::vector<u64> vb_ps = [] {\n"
    "            std::vector<u64> l;\n"
    "            if (const char* v = std::getenv(\"TLG_CAPTURE_VB_PS\")) {\n"
    "                const char* p = v;\n"
    "                while (*p) {\n"
    "                    char* end = nullptr;\n"
    "                    const u64 h = std::strtoull(p, &end, 16);\n"
    "                    if (end == p) { ++p; continue; }\n"
    "                    l.push_back(h);\n"
    "                    p = end;\n"
    "                }\n"
    "            }\n"
    "            return l;\n"
    "        }();\n"
    "        const auto st = pipeline->GetStages();\n"
    "        const Shader::Info* fs = st.size() > 0 ? st[0] : nullptr;\n"
    "        const Shader::Info* vsi = st.size() > 3 ? st[3] : nullptr;\n"
    "        if (fs && std::find(vb_ps.begin(), vb_ps.end(), fs->pgm_hash) != vb_ps.end()) {\n"
    "            char note[1024];\n"
    "            std::snprintf(note, sizeof(note), \"\\n  madden draw ps %08llx vs %08llx indices %u streams %u\",\n"
    "                          (unsigned long long)fs->pgm_hash, (unsigned long long)(vsi ? vsi->pgm_hash : 0),\n"
    "                          regs.num_indices, u32(guest_buffers.size()));\n"
    "            FrameCapture::Note(note);\n"
    "            for (const auto& vb : guest_buffers) {\n"
    "                const u32 size = u32(vb.GetSize()), stride = u32(vb.GetStride());\n"
    "                std::array<float, 12> f{};\n"
    "                if (vb.base_address && size) {\n"
    "                    memory->CopySparseMemory(vb.base_address, reinterpret_cast<u8*>(f.data()),\n"
    "                                             std::min<size_t>(sizeof(f), size));\n"
    "                }\n"
    "                const bool gpu = vb.base_address && size && buffer_cache.IsRegionGpuModified(vb.base_address, size);\n"
    "                const bool cpu = vb.base_address && size && buffer_cache.IsRegionCpuModified(vb.base_address, size);\n"
    "                std::snprintf(note, sizeof(note),\n"
    "                              \"\\n  madden vb at %#llx size %u stride %u gpu_mod %d cpu_mod %d first: %g %g %g %g | %g %g %g %g | %g %g %g %g\",\n"
    "                              (unsigned long long)vb.base_address, size, stride, int(gpu), int(cpu),\n"
    "                              f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9], f[10], f[11]);\n"
    "                FrameCapture::Note(note);\n"
    "            }\n"
    "        }\n"
    "    }\n"
    "\n"
    "    // Object motion research: vertex streams of G-buffer draws.\n    if (FrameCapture::Active() && gbuffer_draw) {")
# 24. Skip only the broken cloth (towel) draws: CPU-simulated vertices with NaN or a huge extent.
replace_once(PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp',
    "    static const bool skip_adjacency = std::getenv(\"TLG_SKIP_ADJACENCY\") != nullptr;\n",
    "    {   // Madden NFL 17 (step 24): cloth (towel) draws whose CPU-simulated vertices blew up are skipped.\n"
    "        // TLG_MADDEN_CLOTH_PS=<hex,...> pixel shaders to check; TLG_MADDEN_CLOTH_MAX extent (default 300).\n"
    "        static const std::vector<u64> cloth_ps = [] {\n"
    "            std::vector<u64> l;\n"
    "            if (const char* v = std::getenv(\"TLG_MADDEN_CLOTH_PS\")) {\n"
    "                const char* p = v;\n"
    "                while (*p) {\n"
    "                    char* end = nullptr;\n"
    "                    const u64 h = std::strtoull(p, &end, 16);\n"
    "                    if (end == p) { ++p; continue; }\n"
    "                    l.push_back(h);\n"
    "                    p = end;\n"
    "                }\n"
    "            }\n"
    "            return l;\n"
    "        }();\n"
    "        static const float cloth_max = [] { const char* v = std::getenv(\"TLG_MADDEN_CLOTH_MAX\"); return v ? float(std::atof(v)) : 300.0f; }();\n"
    "        const auto st = pipeline->GetStages();\n"
    "        const Shader::Info* cfs = (!cloth_ps.empty() && st.size() > 0) ? st[0] : nullptr;\n"
    "        if (cfs && std::find(cloth_ps.begin(), cloth_ps.end(), cfs->pgm_hash) != cloth_ps.end()) {\n"
    "            VertexInputs<vk::VertexInputAttributeDescription2EXT> va;\n"
    "            VertexInputs<vk::VertexInputBindingDescription2EXT> vbd;\n"
    "            VertexInputs<vk::VertexInputBindingDivisorDescriptionEXT> vdv;\n"
    "            VertexInputs<AmdGpu::Buffer> vg;\n"
    "            pipeline->GetVertexInputs(va, vbd, vdv, vg, Regs().vgt_instance_step_rate_0, Regs().vgt_instance_step_rate_1);\n"
    "            if (!vg.empty() && vg[0].base_address) {\n"
    "                const u32 stride = u32(vg[0].GetStride());\n"
    "                const size_t size = std::min<size_t>(vg[0].GetSize(), 1u << 20);\n"
    "                if (stride >= 6 && size >= stride) {\n"
    "                    static thread_local std::vector<u8> cbuf;\n"
    "                    cbuf.resize(size);\n"
    "                    memory->CopySparseMemory(vg[0].base_address, cbuf.data(), size);\n"
    "                    const auto half = [](u16 h) {\n"
    "                        const u32 e = (h >> 10) & 31, m = h & 0x3ff;\n"
    "                        const float s = (h & 0x8000) ? -1.0f : 1.0f;\n"
    "                        if (e == 31) return m ? std::numeric_limits<float>::quiet_NaN() : s * std::numeric_limits<float>::infinity();\n"
    "                        if (e == 0) return s * std::ldexp(float(m), -24);\n"
    "                        return s * std::ldexp(float(m | 0x400), int(e) - 25);\n"
    "                    };\n"
    "                    float mn[3] = {1e30f, 1e30f, 1e30f}, mx[3] = {-1e30f, -1e30f, -1e30f};\n"
    "                    bool bad = false;\n"
    "                    for (size_t o = 0; o + 6 <= size && !bad; o += stride) {\n"
    "                        for (int i = 0; i < 3; ++i) {\n"
    "                            u16 h;\n"
    "                            std::memcpy(&h, &cbuf[o + 2 * i], 2);\n"
    "                            const float f = half(h);\n"
    "                            if (!std::isfinite(f)) { bad = true; break; }\n"
    "                            mn[i] = std::min(mn[i], f);\n"
    "                            mx[i] = std::max(mx[i], f);\n"
    "                        }\n"
    "                    }\n"
    "                    for (int i = 0; i < 3 && !bad; ++i) bad = (mx[i] - mn[i]) > cloth_max;\n"
    "                    if (bad) {\n"
    "                        static std::atomic<u32> cloth_diag{0};\n"
    "                        if (cloth_diag.fetch_add(1, std::memory_order_relaxed) < 20)\n"
    "                            std::printf(\"Madden cloth: skipped a broken towel draw (ps %08llx, %u indices, extent %g %g %g)\\n\",\n"
    "                                        (unsigned long long)cfs->pgm_hash, Regs().num_indices,\n"
    "                                        mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]);\n"
    "                        return;\n"
    "                    }\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "    }\n"
    "\n"
    "    static const bool skip_adjacency = std::getenv(\"TLG_SKIP_ADJACENCY\") != nullptr;\n")

# 25. (OFF) The TLG_WATCH_FILE write watch made the game flicker: it is taken back OUT of probe.c.
def revert_once(path, old, new):
    text = path.read_text(encoding='utf-8')
    if new in text:
        path.write_text(text.replace(new, old, 1), encoding='utf-8'); print(f'  undo {path.name}: step 25 removed')
#     was: TLG_WATCH_FILE write watch (which game code writes a memory range).
revert_once(SRC / 'probe.c',
    "static LONG CALLBACK vectored_fault(EXCEPTION_POINTERS *info) {\n",
    "/* Madden NFL 17 (step 25): TLG_WATCH_FILE=<file> holding \"hexaddr hexsize\": guest writes into that\n"
    " * range are logged once per instruction (re-read every 500 ms; empty file = off). */\n"
    "static volatile uintptr_t watch_lo, watch_hi;\n"
    "static __thread uintptr_t watch_reprotect;\n"
    "static volatile uintptr_t watch_sites[256];\n"
    "static volatile long watch_hits;\n"
    "static int watch_fault(EXCEPTION_POINTERS *info) {\n"
    "    const EXCEPTION_RECORD *r=info->ExceptionRecord;\n"
    "    if (r->ExceptionCode==EXCEPTION_SINGLE_STEP && watch_reprotect) {\n"
    "        DWORD old;\n"
    "        if (watch_hi) VirtualProtect((void *)watch_reprotect,4096,PAGE_READONLY,&old);\n"
    "        watch_reprotect=0;\n"
    "        return 1;\n"
    "    }\n"
    "    if (r->ExceptionCode!=EXCEPTION_ACCESS_VIOLATION || r->NumberParameters<2 || r->ExceptionInformation[0]!=1) return 0;\n"
    "    const uintptr_t a=(uintptr_t)r->ExceptionInformation[1];\n"
    "    if (a<watch_lo || a>=watch_hi) return 0;\n"
    "    const uintptr_t rip=(uintptr_t)info->ContextRecord->Rip;\n"
    "    const long hit=InterlockedIncrement(&watch_hits);\n"
    "    int seen=0;\n"
    "    for (int i=0;i<256;++i) {\n"
    "        if (watch_sites[i]==rip) { seen=1; break; }\n"
    "        if (!watch_sites[i]) { watch_sites[i]=rip; break; }\n"
    "    }\n"
    "    if (!seen) {\n"
    "        char where[256];\n"
    "        describe_address(where,sizeof(where),rip);\n"
    "        fprintf(stderr,\"Watch: write to %p (+%#llx) by %s, thread %lu, hit %ld, rsp %p\\n\",(void *)a,\n"
    "                (unsigned long long)(a-watch_lo),where,GetCurrentThreadId(),hit,(void *)(uintptr_t)info->ContextRecord->Rsp);\n"
    "        uintptr_t rbp=(uintptr_t)info->ContextRecord->Rbp;\n"
    "        for (int depth=0; depth<6 && rbp; ++depth) {\n"
    "            uintptr_t frame[2];\n"
    "            SIZE_T got=0;\n"
    "            if (!ReadProcessMemory(GetCurrentProcess(),(void *)rbp,frame,sizeof(frame),&got) || got!=sizeof(frame) || frame[0]<=rbp) break;\n"
    "            describe_address(where,sizeof(where),frame[1]);\n"
    "            fprintf(stderr,\"  caller #%d %s\\n\",depth,where);\n"
    "            rbp=frame[0];\n"
    "        }\n"
    "        fflush(stderr);\n"
    "    }\n"
    "    if (gpu_enabled) (void)tlggpu_handle_fault(info,(void *)a);   /* keep GPU page tracking informed */\n"
    "    DWORD old;\n"
    "    VirtualProtect((void *)(a&~(uintptr_t)4095),4096,PAGE_READWRITE,&old);\n"
    "    watch_reprotect=a&~(uintptr_t)4095;\n"
    "    info->ContextRecord->EFlags|=0x100;   /* single step, then protect the page again */\n"
    "    return 1;\n"
    "}\n"
    "static DWORD WINAPI watch_poll(void *arg) {\n"
    "    const char *path=(const char *)arg;\n"
    "    unsigned long long cur_lo=0, cur_size=0;\n"
    "    for (;;) {\n"
    "        unsigned long long lo=0, size=0;\n"
    "        FILE *f=fopen(path,\"r\");\n"
    "        if (f) { if (fscanf(f,\"%llx %llx\",&lo,&size)!=2) { lo=0; size=0; } fclose(f); }\n"
    "        if (lo!=cur_lo || size!=cur_size) {\n"
    "            DWORD old;\n"
    "            if (cur_lo && cur_size) {\n"
    "                watch_hi=0; watch_lo=0;\n"
    "                VirtualProtect((void *)(uintptr_t)(cur_lo&~4095ull),(SIZE_T)((cur_lo+cur_size+4095)&~4095ull)-(cur_lo&~4095ull),PAGE_READWRITE,&old);\n"
    "            }\n"
    "            cur_lo=lo; cur_size=size;\n"
    "            if (lo && size) {\n"
    "                for (int i=0;i<256;++i) watch_sites[i]=0;\n"
    "                watch_hits=0;\n"
    "                watch_lo=(uintptr_t)lo; watch_hi=(uintptr_t)(lo+size);\n"
    "                const BOOL ok=VirtualProtect((void *)(uintptr_t)(lo&~4095ull),(SIZE_T)((lo+size+4095)&~4095ull)-(lo&~4095ull),PAGE_READONLY,&old);\n"
    "                fprintf(stderr,\"Watch: armed %#llx size %#llx (%s)\\n\",lo,size,ok?\"ok\":\"VirtualProtect failed\");\n"
    "            } else {\n"
    "                fprintf(stderr,\"Watch: off\\n\");\n"
    "            }\n"
    "            fflush(stderr);\n"
    "        }\n"
    "        Sleep(500);\n"
    "    }\n"
    "    return 0;\n"
    "}\n"
    "static LONG CALLBACK vectored_fault(EXCEPTION_POINTERS *info) {\n"
    "    if ((watch_hi || watch_reprotect) && watch_fault(info)) return EXCEPTION_CONTINUE_EXECUTION;   /* Madden NFL 17, step 25 */\n"
    )
revert_once(SRC / 'probe.c',
    "    boot_step(\"entering the game\");\n",
    "    { const char *watch_path=getenv(\"TLG_WATCH_FILE\");   /* Madden NFL 17, step 25 */\n"
    "      if (watch_path) CloseHandle(CreateThread(NULL,0,watch_poll,(void *)watch_path,0,NULL)); }\n"
    "    boot_step(\"entering the game\");\n")
# 26. Madden NFL 17 (step 26): The Dick Van Harn Show - in-game radio.
#     mod/radio/radio_daemon.py records episodes into TLG_RADIO_DIR; the overlay plays them in the menus,
#     pauses while the field is being drawn (gameplay), and shows an ON AIR banner. F9 pause, Shift+F9 skip.
_VK = PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp'
patch(_VK, 'namespace Vulkan {\n', 'void TlgRadioGameplaySeen();   // Madden NFL 17, step 26\n', before=True)
replace_once(_VK,
    "                auto* s = MaddenBcStoreFind(desc.info.guest_address);\n",
    "                auto* s = MaddenBcStoreFind(desc.info.guest_address);\n"
    "                if (s) TlgRadioGameplaySeen();   // Madden NFL 17, step 26: the field is on screen\n")
_OV = PORT / 'gpu' / 'shim' / 'tlg_overlay.cpp'
patch(_OV, 'namespace TlgOverlay {\n', (HERE / 'radio_globals.inc').read_text(encoding='utf-8'), before=True)
patch(_OV, 'void Render(vk::CommandBuffer cmdbuf, vk::ImageView view, vk::Extent2D extent) {\n',
      (HERE / 'radio_player.inc').read_text(encoding='utf-8'), before=True)
replace_once(_OV,
    "    if (!menu_open) {\n        SaveDialogs();\n    }\n",
    "    if (!menu_open) {\n        SaveDialogs();\n    }\n"
    "    RadioFrame(loading, menu_open);   // Madden NFL 17, step 26\n")
replace_once(_OV,
    "        // tlg: F10 shows or hides the performance overlay (FPS counter) at any time.\n",
    "        // Madden NFL 17 (step 26): F9 pauses the radio show, Shift+F9 skips the episode.\n"
    "        if (down && !event.key.repeat && event.key.key == SDLK_F9) {\n"
    "            if (event.key.mod & SDL_KMOD_SHIFT) g_tlg_radio_cmd.store(2);\n"
    "            else g_tlg_radio_user_paused.store(!g_tlg_radio_user_paused.load());\n"
    "            return true;\n"
    "        }\n"
    "        // tlg: F10 shows or hides the performance overlay (FPS counter) at any time.\n")
# 26b. Game sound gain (the radio dips it while the show is on).
replace_once(SRC / 'runtime_audio.c',
    "static uint64_t now_ns(void) {",
    "volatile float tlg_game_audio_duck=1.0f;   /* Madden NFL 17, step 26: set by the radio player */\n"
    "static float duck_applied[PORTS];\n"
    "static uint64_t now_ns(void) {")
replace_once(SRC / 'runtime_audio.c',
    "            SDL_PutAudioStreamData(p->stream,converted,(int)bytes);\n",
    "            { const float g=tlg_game_audio_duck; const int pi=(int)(p-ports);   /* Madden NFL 17, step 26 */\n"
    "              if (g!=duck_applied[pi]) { SDL_SetAudioStreamGain(p->stream,g); duck_applied[pi]=g; } }\n"
    "            SDL_PutAudioStreamData(p->stream,converted,(int)bytes);\n")
# Final check: every Madden function / block is in vk_rasterizer.cpp exactly once.
_final = (PORT / 'gpu' / 'shadps4' / 'video_core' / 'renderer_vulkan' / 'vk_rasterizer.cpp').read_text(encoding='utf-8')
for _sig in ('bool MaddenMipDirty(unsigned long long address, bool set, unsigned levels) {',
             'bool MaddenMipKnown(unsigned long long address) {',
             'bool MaddenBcKnown(unsigned long long address) {',
             'bool MaddenRedirectTexture(AmdGpu::Image& t) {',
             'Madden mip rebuild:', 'field dump (apply_madden.py step 14)', 'Madden NFL 17 (step 16): BC texture encoded', 'step 17: which image this encode pass wrote', 'step 19 v13: encoded BC level -> our own buffer', 'Madden NFL 17 (step 20): BC blocks the game encodes', 'static void MaddenBc1Derive(', 'Madden NFL 17 (step 23): TLG_CAPTURE_VB_PS', 'Madden NFL 17 (step 24): cloth (towel) draws', 'static bool MaddenSkipDraw(const GraphicsPipeline* p, bool indirect = false, u32 count = 0) {', 'bool MaddenBcTarget(unsigned long long address, u32* image_index, bool set) {', 'void MaddenRecordBcWriter(unsigned long long address, u32 level, u32 image_index) {'):
    if _final.count(_sig) != 1:
        sys.exit(f'CHECK FAILED: {_sig!r} appears {_final.count(_sig)} times in vk_rasterizer.cpp (tell Claude)')
print('All Madden changes applied.')
