// ===== Madden NFL 17 (step 26): The Dick Van Harn Show (in-game radio), shared state =====
std::atomic<long long> g_tlg_radio_field_ms{-100000};
std::atomic<int> g_tlg_radio_cmd{0};          // 2 = skip episode
std::atomic<bool> g_tlg_radio_user_paused{false};
extern "C" volatile float tlg_game_audio_duck;   // runtime_audio.c: gain on the game's own sound
void TlgRadioGameplaySeen() { g_tlg_radio_field_ms.store((long long)SDL_GetTicks(), std::memory_order_relaxed); }

