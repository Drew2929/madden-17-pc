// ===== Madden NFL 17 (step 26): The Dick Van Harn Show player =====
namespace {
struct RadioSeg { float t; std::string label; };
struct RadioState {
    bool init = false;
    std::string dir;
    float volume = 0.9f;
    SDL_AudioStream* stream = nullptr;
    Uint8* buf = nullptr;
    Uint32 len = 0;
    SDL_AudioSpec spec{};
    std::string current, played;
    std::vector<RadioSeg> segs;
    bool paused = false;
    float gain = 0.f;       // radio fade in/out
    float duck = 1.f;       // game sound level while the show is on
    long long last_ms = 0;
    long long last_poll = 0, next_start = 0;
    int bytes_per_sec = 1;
};
RadioState radio;
std::string RadioRead(const std::string& p) {
    std::string s;
    FILE* f = std::fopen(p.c_str(), "rb");
    if (!f) return s;
    char b[4096];
    size_t n;
    while ((n = std::fread(b, 1, sizeof b, f)) > 0) s.append(b, n);
    std::fclose(f);
    while (!s.empty() && (s.back() == '\n' || s.back() == '\r' || s.back() == ' ')) s.pop_back();
    return s;
}
void RadioWrite(const std::string& p, const std::string& s) {
    FILE* f = std::fopen(p.c_str(), "wb");
    if (f) { std::fwrite(s.data(), 1, s.size(), f); std::fclose(f); }
}
void RadioStop() {
    if (radio.stream) { SDL_DestroyAudioStream(radio.stream); radio.stream = nullptr; }
    if (radio.buf) { SDL_free(radio.buf); radio.buf = nullptr; }
    radio.len = 0;
    radio.segs.clear();
}
void RadioFinish() {
    radio.played = radio.current;
    RadioWrite(radio.dir + "/played.txt", radio.played);
    RadioStop();
    radio.current.clear();
}
bool RadioStart(const std::string& name) {
    RadioStop();
    const std::string path = radio.dir + "/" + name;
    if (!SDL_LoadWAV(path.c_str(), &radio.spec, &radio.buf, &radio.len)) {
        std::fprintf(stderr, "Radio: cannot load %s: %s\n", path.c_str(), SDL_GetError());
        radio.played = name;   // do not retry a broken file every few seconds
        return false;
    }
    radio.stream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &radio.spec, nullptr, nullptr);
    if (!radio.stream) {
        std::fprintf(stderr, "Radio: no audio device: %s\n", SDL_GetError());
        SDL_free(radio.buf); radio.buf = nullptr; radio.played = name;
        return false;
    }
    SDL_SetAudioStreamGain(radio.stream, 0.f);
    radio.gain = 0.f;
    radio.last_ms = (long long)SDL_GetTicks();
    SDL_PutAudioStreamData(radio.stream, radio.buf, (int)radio.len);
    SDL_FlushAudioStream(radio.stream);
    SDL_ResumeAudioStreamDevice(radio.stream);
    radio.bytes_per_sec = SDL_AUDIO_FRAMESIZE(radio.spec) * radio.spec.freq;
    if (radio.bytes_per_sec <= 0) radio.bytes_per_sec = 1;
    radio.current = name;
    radio.paused = false;
    const std::string lab = RadioRead(path + ".txt");
    size_t p0 = 0;
    while (p0 < lab.size()) {
        size_t e = lab.find('\n', p0);
        if (e == std::string::npos) e = lab.size();
        const std::string ln = lab.substr(p0, e - p0);
        p0 = e + 1;
        const size_t bar = ln.find('|');
        if (bar != std::string::npos) radio.segs.push_back({(float)std::atof(ln.substr(0, bar).c_str()), ln.substr(bar + 1)});
    }
    std::fprintf(stderr, "Radio: on air %s\n", name.c_str());
    return true;
}
float RadioPos() {
    if (!radio.stream) return 0.f;
    int q = SDL_GetAudioStreamQueued(radio.stream);
    if (q < 0) q = 0;
    return float((long long)radio.len - q) / float(radio.bytes_per_sec);
}
void RadioFrame(bool loading, bool menu_open) {
    if (!radio.init) {
        radio.init = true;
        const char* d = std::getenv("TLG_RADIO_DIR");
        if (!d || !*d) return;
        radio.dir = d;
        SDL_InitSubSystem(SDL_INIT_AUDIO);
        const std::string v = RadioRead(radio.dir + "/volume.txt");
        if (!v.empty()) radio.volume = std::clamp(std::atoi(v.c_str()) / 100.f, 0.f, 2.f);
        radio.played = RadioRead(radio.dir + "/played.txt");
        std::fprintf(stderr, "Radio: watching %s (volume %d%%)\n", radio.dir.c_str(), int(radio.volume * 100 + 0.5f));
    }
    if (radio.dir.empty()) return;
    const long long now = (long long)SDL_GetTicks();
    {   // game sound: down to 30% while the show is audible, back up when it stops or pauses
        const bool on = radio.stream && !radio.paused && radio.gain > 0.f;
        const float target = on ? 0.3f : 1.f;
        const float step = std::clamp((now - radio.last_ms) / 1000.f, 0.f, 0.1f) / 1.0f;   // ~1 s fade
        radio.duck = target < radio.duck ? std::max(target, radio.duck - step) : std::min(target, radio.duck + step);
        tlg_game_audio_duck = radio.duck;
        if (!radio.stream) radio.last_ms = now;
    }
    if (g_tlg_radio_cmd.exchange(0) == 2 && radio.stream) RadioFinish();
    const bool in_game = now - g_tlg_radio_field_ms.load(std::memory_order_relaxed) < 2500;
    const bool want_pause = in_game || loading || g_tlg_radio_user_paused.load();
    if (!radio.stream) {
        if (now - radio.last_poll > 3000) {
            radio.last_poll = now;
            const std::string latest = RadioRead(radio.dir + "/latest.txt");
            if (!latest.empty() && latest != radio.played) {
                if (!radio.next_start) radio.next_start = now + 5000;   // a short beat after reaching the menus
                if (now >= radio.next_start && !want_pause) { radio.next_start = 0; RadioStart(latest); }
            } else {
                radio.next_start = 0;
            }
        }
        if (want_pause) radio.next_start = 0;
        return;
    }
    // Fades: the show fades out before it pauses and fades back in; the game's sound dips under it.
    const float dt = std::clamp((now - radio.last_ms) / 1000.f, 0.f, 0.1f);
    radio.last_ms = now;
    if (want_pause) {
        radio.gain = std::max(0.f, radio.gain - dt / 0.5f);              // 0.5 s fade out
        if (radio.gain <= 0.f && !radio.paused) { radio.paused = true; SDL_PauseAudioStreamDevice(radio.stream); }
    } else {
        if (radio.paused) { radio.paused = false; SDL_ResumeAudioStreamDevice(radio.stream); }
        radio.gain = std::min(1.f, radio.gain + dt / 1.2f);               // 1.2 s fade in
    }
    SDL_SetAudioStreamGain(radio.stream, radio.volume * radio.gain);
    if (SDL_GetAudioStreamQueued(radio.stream) <= 0) { RadioFinish(); return; }
    if (in_game || loading || menu_open) return;
    const float pos = RadioPos();
    std::string label = "Welcome in";
    for (const auto& s : radio.segs) if (s.t <= pos) label = s.label;
    const ImGuiViewport* vp = ImGui::GetMainViewport();
    ImGui::SetNextWindowPos(ImVec2(vp->WorkPos.x + vp->WorkSize.x - 24.f, vp->WorkPos.y + 24.f), ImGuiCond_Always, ImVec2(1.f, 0.f));
    ImGui::SetNextWindowBgAlpha(0.75f);
    if (ImGui::Begin("##tlg_radio", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize |
                     ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoNav |
                     ImGuiWindowFlags_NoSavedSettings)) {
        const bool lit = radio.paused || (now / 700) % 2 == 0;
        ImGui::TextColored(radio.paused ? ImVec4(0.7f, 0.7f, 0.7f, 1.f) : (lit ? ImVec4(1.f, 0.22f, 0.18f, 1.f) : ImVec4(0.55f, 0.1f, 0.1f, 1.f)),
                           radio.paused ? "PAUSED" : "ON AIR");
        ImGui::SameLine();
        ImGui::TextUnformatted("The Dick Van Harn Show");
        ImGui::TextUnformatted(label.c_str());
        ImGui::TextDisabled("F9 pause   Shift+F9 skip");
    }
    ImGui::End();
}
} // namespace

