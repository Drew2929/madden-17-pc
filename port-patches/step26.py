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
