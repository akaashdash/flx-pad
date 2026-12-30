// Test only: reports Mixxx's settings back over MIDI. The only controls it sets are recording
// and deck 1's position, both for the sound checks, and a deck's remembered loop, to forget it.
var FLXPadProbe = {sent: {}, watch: []};

FLXPadProbe.list = function() {
    const out = [];
    const add = function(group, keys) {
        keys.forEach(function(key) { out.push([group, key]); });
    };
    const range = function(n) {
        const a = [];
        for (let i = 1; i <= n; i++) { a.push(i); }
        return a;
    };
    [1, 2].forEach(function(d) {
        const ch = "[Channel" + d + "]";
        add(ch, ["track_loaded", "track_samples", "play", "playposition", "rate", "rateRange", "bpm", "file_bpm",
            "volume", "pregain", "pfl", "sync_enabled", "sync_leader", "loop_enabled", "loop_start_position",
            "loop_end_position", "beatloop_size", "beatjump_size", "pitch", "pitch_adjust", "keylock", "quantize",
            "reverse", "reverseroll", "slip_enabled", "scratch2_enable", "scratch2", "cue_point", "bpm_tap",
            "waveform_zoom"]);
        add(ch, range(8).map(function(i) { return "hotcue_" + i + "_position"; }));
        add("[EqualizerRack1_" + ch + "_Effect1]", ["parameter1", "parameter2", "parameter3"]);
        add("[QuickEffectRack1_" + ch + "]", ["super1", "enabled", "loaded_chain_preset"]);
    });
    add("[Master]", ["crossfader", "headMix", "gain", "headGain"]);
    [1, 2, 3, 4].forEach(function(u) {
        const unit = "[EffectRack1_EffectUnit" + u + "]";
        add(unit, ["mix", "super1", "enabled", "focused_effect", "group_[Channel1]_enable", "group_[Channel2]_enable"]);
        [1, 2, 3].forEach(function(e) {
            const slot = "[EffectRack1_EffectUnit" + u + "_Effect" + e + "]";
            add(slot, ["loaded", "loaded_effect", "enabled", "meta", "num_parameters", "num_button_parameters"]);
            add(slot, range(7).map(function(i) { return "parameter" + i; }));
        });
    });
    add("[Sampler1]", ["track_loaded", "play"]);
    add("[Sampler5]", ["track_loaded", "play"]);
    add("[Library]", ["focused_widget"]);
    add("[Master]", ["maximize_library"]);
    return out.concat(FLXPadProbe.extra || []);
};

// One short SysEx per value: F0 7D "index=value" F7 (7D is the non-commercial ID).
FLXPadProbe.report = function(all) {
    FLXPadProbe.watch.forEach(function(item, i) {
        const value = String(Math.round(engine.getValue(item[0], item[1]) * 100000) / 100000);
        if (!all && FLXPadProbe.sent[i] === value) { return; }
        FLXPadProbe.sent[i] = value;
        const text = i + "=" + value;
        const bytes = [0xF0, 0x7D];
        for (let c = 0; c < text.length; c++) { bytes.push(text.charCodeAt(c)); }
        bytes.push(0xF7);
        midi.sendSysexMsg(bytes, bytes.length);
    });
};

// Note 0x9D 0x00, by velocity: 127 sends the list of names, then every value. 1 starts or stops
// recording. 10 to 13 put deck 1 at the start of that quarter of its track. 21 and 22 forget the
// loop that deck 1 or 2 remembers (no button can).
FLXPadProbe.dump = function(_channel, _control, value) {
    if (value === 0) { return; }
    if (value === 1) {
        engine.setValue("[Recording]", "toggle_recording", 1);
        return;
    }
    if (value >= 10 && value <= 13) {
        engine.setValue("[Channel1]", "playposition", (value - 10) / 4);
        return;
    }
    if (value === 21 || value === 22) {
        const deck = "[Channel" + (value - 20) + "]";
        engine.setValue(deck, "loop_end_position", -1);
        engine.setValue(deck, "loop_start_position", -1);
        return;
    }
    FLXPadProbe.watch.forEach(function(item, i) {
        const text = "n" + i + "=" + item[0] + "|" + item[1];
        const bytes = [0xF0, 0x7D];
        for (let c = 0; c < text.length; c++) { bytes.push(text.charCodeAt(c)); }
        bytes.push(0xF7);
        midi.sendSysexMsg(bytes, bytes.length);
    });
    FLXPadProbe.report(true);
};

// Note 0x9D 0x7E: reports what changed, then echoes the velocity. MIDI is handled in order, so the
// echo tells the test that Mixxx has handled everything sent before it.
FLXPadProbe.ping = function(_channel, _control, value) {
    if (value === 0) { return; }
    FLXPadProbe.report(false);
    const text = "p=" + value;
    const bytes = [0xF0, 0x7D];
    for (let c = 0; c < text.length; c++) { bytes.push(text.charCodeAt(c)); }
    bytes.push(0xF7);
    midi.sendSysexMsg(bytes, bytes.length);
};

FLXPadProbe.init = function() {
    FLXPadProbe.watch = FLXPadProbe.list();
    FLXPadProbe.timer = engine.beginTimer(100, function() { FLXPadProbe.report(false); });
};

FLXPadProbe.shutdown = function() {
    engine.stopTimer(FLXPadProbe.timer);
};
