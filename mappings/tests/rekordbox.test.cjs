// Run: node --test mappings/tests/
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const dist = path.join(__dirname, "..", "dist");

// A stand-in for Mixxx: controls are a plain map, one-shot timers run when flushed.
function load() {
    const values = new Map(), calls = [], timers = new Map(), lights = new Map(), scratches = [];
    let nextTimer = 1;
    const get = (g, k) => values.get(`${g} ${k}`) ?? 0;
    const engine = {
        getValue: get,
        setValue: (g, k, v) => { values.set(`${g} ${k}`, v); calls.push([g, k, v]); },
        getParameter: get, setParameter: (g, k, v) => engine.setValue(g, k, v),
        beginTimer: (_ms, fn) => { timers.set(nextTimer, fn); return nextTimer++; },
        stopTimer: (id) => timers.delete(id),
        brake: (deck, on, ...rest) => calls.push(["brake", deck, on, ...rest]),
        spinback: (deck, on) => calls.push(["spinback", deck, on]),
        makeConnection: () => ({trigger() {}, disconnect() {}}),
        softTakeover() {}, softTakeoverIgnoreNextValue() {}, softStart() {},
        scratchEnable: (deck, ...rest) => scratches.push(["enable", deck, ...rest]),
        scratchDisable: (deck, ramp) => scratches.push(["disable", deck, ramp]), scratchTick() {}, isScratching: () => false, trigger() {},
    };
    const script = {
        deckFromGroup: (g) => Number(g.match(/Channel(\d)/)[1]),
        triggerControl: (g, k) => calls.push([g, k, 1]),
        absoluteLin: (v) => v, toggleControl() {}, samplerRegEx: /^\[Sampler(\d+)\]$/,
    };
    const midi = {sendShortMsg: (status, note, value) => lights.set(status << 8 | note, value), sendSysexMsg() {}};
    const context = vm.createContext({
        engine, script, midi, components: {}, console, print() {},
    });
    for (const file of ["Pioneer-DDJ-FLX4-2.0.script.js", "Pioneer-DDJ-FLX4-rekordbox-scripts.js"]) {
        vm.runInContext(fs.readFileSync(path.join(dist, file), "utf8"), context, {filename: file});
    }
    const run = (code) => vm.runInContext(code, context);
    const flush = () => { for (const [id, fn] of [...timers]) { timers.delete(id); fn(); } };
    const light = (status, note) => lights.get(status << 8 | note) ?? 0;
    return {run, flush, calls, get, script, light, scratches, set: (g, k, v) => values.set(`${g} ${k}`, v)};
}

const pad = (m, note, value, deck = 1) =>
    m.run(`PioneerDDJFLX4.padFxPadPressed(0, ${note}, ${value}, 0x97, "[Channel${deck}]")`);
const unit = "[EffectRack1_EffectUnit2]", slot = "[EffectRack1_EffectUnit2_Effect1]";

test("a pad effect applies only while held", () => {
    const m = load();
    pad(m, 0x11, 127);
    m.flush();
    assert.equal(m.get(slot, "loaded_effect"), 15);
    assert.equal(m.get(slot, "parameter1"), 0.5);
    assert.equal(m.get(unit, "group_[Channel1]_enable"), 1);
    pad(m, 0x11, 0);
    assert.equal(m.get(unit, "group_[Channel1]_enable"), 0);
    assert.equal(m.get(slot, "enabled"), 0);
});

test("releasing before the effect has loaded leaves it off", () => {
    const m = load();
    pad(m, 0x10, 127);
    pad(m, 0x10, 0);
    m.flush();
    assert.equal(m.get(slot, "enabled"), 0);
    assert.equal(m.get(unit, "group_[Channel1]_enable"), 0);
});

test("with two pads held, releasing the newer returns to the older", () => {
    const m = load();
    pad(m, 0x10, 127);
    pad(m, 0x13, 127);
    m.flush();
    assert.equal(m.get(slot, "loaded_effect"), 3);
    pad(m, 0x13, 0);
    m.flush();
    assert.equal(m.get(slot, "loaded_effect"), 15);
    assert.equal(m.get(slot, "enabled"), 1);
    pad(m, 0x10, 0);
    assert.equal(m.get(slot, "enabled"), 0);
});

test("rolls, brake and spinback start and stop on the right deck", () => {
    const m = load();
    pad(m, 0x52, 127, 2);
    pad(m, 0x52, 0, 2);
    pad(m, 0x56, 127);
    pad(m, 0x56, 0);
    assert.deepEqual(m.calls, [
        ["[Channel2]", "beatlooproll_0.25_activate", 1], ["[Channel2]", "beatlooproll_0.25_activate", 0],
        ["brake", 1, true], ["brake", 1, false], ["[Channel1]", "scratch2", 0],
    ]);
});

test("shutdown releases held pads", () => {
    const m = load();
    pad(m, 0x10, 127);
    m.flush();
    m.run("PioneerDDJFLX4.shutdown()");
    assert.equal(m.get(slot, "enabled"), 0);
});

test("beat arrows change the time setting of whichever effect is focused", () => {
    const focused = "[EffectRack1_EffectUnit1_Effect2]";
    // [loaded_effect, parameter that holds time, value after one press of the right arrow]
    for (const [effect, parameter, after] of [[15, 1, 1], [13, 1, 1], [5, 1, 1], [2, 2, 0.25], [3, null], [14, null]]) {
        const m = load();
        m.set("[EffectRack1_EffectUnit1]", "focused_effect", 2);
        m.set(focused, "loaded_effect", effect);
        m.set(focused, "parameter1", 0.5);
        m.set(focused, "parameter2", 0.5);
        m.run("PioneerDDJFLX4.beatFxRightPressed(0, 0x4B, 127)");
        for (const n of [1, 2]) {
            assert.equal(m.get(focused, `parameter${n}`), n === parameter ? after : 0.5, `effect ${effect}`);
        }
        m.run("PioneerDDJFLX4.beatFxLeftPressed(0, 0x4A, 127)");
        m.run("PioneerDDJFLX4.beatFxLeftPressed(0, 0x4A, 0)");
        for (const n of [1, 2]) assert.equal(m.get(focused, `parameter${n}`), 0.5, `effect ${effect} back`);
    }
});

test("a pad effect reaches only its own deck", () => {
    const m = load();
    m.set(unit, "group_[Channel2]_enable", 1);
    m.set(unit, "enabled", 0);
    pad(m, 0x10, 127);
    m.flush();
    assert.equal(m.get(unit, "enabled"), 1);
    assert.equal(m.get(unit, "group_[Channel1]_enable"), 1);
    assert.equal(m.get(unit, "group_[Channel2]_enable"), 0);
});

test("cue/loop call steps to the nearest hot cue, or resizes a running loop", () => {
    const m = load(), g = "[Channel1]";
    m.set(g, "track_loaded", 1);
    m.set(g, "track_samples", 1000000);
    m.set(g, "track_samplerate", 44100);
    m.set(g, "playposition", 0.5);
    for (let cue = 1; cue <= 36; cue++) m.set(g, `hotcue_${cue}_position`, -1);
    m.set(g, "hotcue_1_position", 100000);
    m.set(g, "hotcue_2_position", 900000);
    m.set(g, "hotcue_3_position", 700000);
    m.run(`PioneerDDJFLX4.cueLoopCallRight(0, 0, 127, 0x90, "${g}")`);
    m.run(`PioneerDDJFLX4.cueLoopCallLeft(0, 0, 127, 0x90, "${g}")`);
    m.set(g, "loop_enabled", 1);
    m.run(`PioneerDDJFLX4.cueLoopCallLeft(0, 0, 127, 0x90, "${g}")`);
    assert.deepEqual(m.calls.map((c) => c[1]), ["hotcue_3_gotoandstop", "hotcue_1_gotoandstop", "loop_halve"]);
});

test("sync toggles the lock, and tempo ranges are rekordbox's", () => {
    const m = load(), g = "[Channel1]";
    const press = () => m.run(`PioneerDDJFLX4.syncPressed(0, 0, 127, 0x90, "${g}")`);
    press();
    assert.equal(m.get(g, "sync_enabled"), 1);
    press();
    assert.equal(m.get(g, "sync_enabled"), 0);
    assert.deepEqual([...m.run("PioneerDDJFLX4.tempoRanges")], [0.06, 0.10, 0.16, 1.0]);
});

test("hot cues have one bank: HOT CUE pressed again changes nothing", () => {
    const m = load(), g = "[Channel1]";
    m.run(`PioneerDDJFLX4.padModeKeyPressed(0, 0x1B, 127, 0x90, "${g}")`);
    const before = m.calls.length;
    for (let press = 0; press < 3; press++) {
        m.run(`PioneerDDJFLX4.padModeKeyPressed(0, 0x1B, 127, 0x90, "${g}")`);
        assert.equal(m.run(`PioneerDDJFLX4.getHotcueBank("${g}")`), 0);
    }
    assert.equal(m.calls.length, before, "no control touched");
    assert.equal(m.run("PioneerDDJFLX4.hotcueBankCount"), 1);
});

test("SHIFT + LOAD 2 enlarges the library, SHIFT + LOAD 1 does nothing", () => {
    const m = load();
    const toggles = [];
    m.script.toggleControl = (g, k) => toggles.push(`${g} ${k}`);
    m.run(`PioneerDDJFLX4.loadShiftPressed(0, 0x68, 127, 0x96, "[Channel1]")`);
    assert.deepEqual(toggles, []);
    m.run(`PioneerDDJFLX4.loadShiftPressed(0, 0x7A, 127, 0x96, "[Channel2]")`);
    m.run(`PioneerDDJFLX4.loadShiftPressed(0, 0x7A, 0, 0x96, "[Channel2]")`);
    assert.deepEqual(toggles, ["[Master] maximize_library"]);
    assert.deepEqual(m.calls, []);
});

test("BROWSE press moves between tree and track list, with and without SHIFT", () => {
    const m = load(), library = "[Library]";
    m.set(library, "focused_widget", 3);
    const press = (note) => {
        m.run(`PioneerDDJFLX4.browsePress(0, ${note}, 127, 0x96, "[Library]")`);
        m.run(`PioneerDDJFLX4.browsePress(0, ${note}, 0, 0x96, "[Library]")`);
        return m.get(library, "focused_widget");
    };
    const keys = () => m.calls.filter(([g]) => g === library).map(([, k]) => k).filter((k) => /^Move/.test(k));
    assert.equal(press(0x41), 2);
    assert.deepEqual(keys(), [], "from the track list no folder is opened");
    assert.equal(press(0x42), 3);
    assert.deepEqual(keys(), ["MoveLeft"], "SHIFT + press in the tree closes the folder");
    assert.equal(press(0x42), 2);
    assert.deepEqual(keys(), ["MoveLeft"]);
    assert.equal(press(0x41), 3);
    assert.deepEqual(keys(), ["MoveLeft", "MoveRight"], "the plain press in the tree opens it");
});

// Every "group key" bound to (status, note) in one half of the rekordbox XML: inputs or lights.
function bound(status, note, part = 0) {
    const xml = fs.readFileSync(path.join(dist, "Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml"), "utf8");
    const row = /<group>([^<]*)<\/group>\s*<key>([^<]*)<\/key>\s*<status>(0x\w+)<\/status>\s*(?:<!--[^>]*-->\s*)?<midino>(0x\w+)<\/midino>/g;
    return [...xml.split("</controls>")[part].matchAll(row)]
        .filter(([, , , s, n]) => Number(s) === status && Number(n) === note).map(([, g, k]) => `${g} ${k}`);
}

test("the rekordbox XML binds what rekordbox does differently from Basic", () => {
    const inputs = fs.readFileSync(path.join(dist, "Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml"), "utf8")
        .split("</controls>")[0];
    for (const deck of [0, 1]) {
        const ch = `[Channel${deck + 1}]`, pads = 0x97 + deck * 2;
        const expected = [
            [0x90 + deck, 0x0E, "PioneerDDJFLX4.playPressed"], [0x90 + deck, 0x0B, "PioneerDDJFLX4.playPressed"],
            [0x90 + deck, 0x3E, "FLXPadRekordbox.cueDelete"], [0x90 + deck, 0x3D, "FLXPadRekordbox.cueSave"],
            [0x90 + deck, 0x4C, "FLXPadRekordbox.nothing"], [0x90 + deck, 0x4E, "FLXPadRekordbox.nothing"],
            [0x90 + deck, 0x10, "PioneerDDJFLX4.loopInPressed"], [0x90 + deck, 0x11, "PioneerDDJFLX4.loopOutPressed"],
            [0x90 + deck, 0x66, "FLXPadRekordbox.faderStart"], [0x90 + deck, 0x52, "FLXPadRekordbox.faderStop"],
            [pads + 1, 0x26, "FLXPadRekordbox.beatJumpSize"], [pads + 1, 0x27, "FLXPadRekordbox.beatJumpSize"],
        ];
        for (let pad = 0; pad < 8; pad++) expected.push([pads, 0x20 + pad, "FLXPadRekordbox.beatJumpPad"]);
        for (const [status, note, key] of expected) {
            assert.deepEqual(bound(status, note), [`${ch} ${key}`], `${status.toString(16)} ${note.toString(16)}`);
        }
        for (let pad = 0; pad < 6; pad++) assert.deepEqual(bound(pads + 1, 0x20 + pad), [], "SHIFT + BEAT JUMP pads 1-6");
    }
    assert.ok(!inputs.includes("reverseroll") && !inputs.includes("beatjump_") && !inputs.includes("quickJump"));
    // Extended keeps ElHanko's own.
    const extended = fs.readFileSync(path.join(dist, "Pioneer-DDJ-FLX4-flxpad-extended.midi.xml"), "utf8");
    assert.ok(extended.includes("<key>reverseroll</key>") && extended.includes("<key>beatjump_32_forward</key>"));
});

test("SHIFT + PLAY toggles play like PLAY", () => {
    const m = load(), g = "[Channel1]";
    const toggles = [];
    m.script.toggleControl = (group, k) => toggles.push(`${group} ${k}`);
    m.run(`PioneerDDJFLX4.playPressed(0, 0x0E, 127, 0x90, "${g}")`);
    m.run(`PioneerDDJFLX4.playPressed(0, 0x0E, 0, 0x90, "${g}")`);
    assert.deepEqual(toggles, ["[Channel1] play"]);
});

test("every script function the XML names exists", () => {
    for (const name of fs.readdirSync(dist).filter((f) => f.endsWith(".xml"))) {
        const m = load();
        if (name.includes("extended")) {
            continue; // Extended's script needs more of Mixxx than this stand-in provides
        }
        const xml = fs.readFileSync(path.join(dist, name), "utf8");
        for (const [, key] of xml.matchAll(/<key>((?:PioneerDDJFLX4|FLXPadRekordbox)\.[\w.]+)<\/key>/g)) {
            assert.equal(m.run(`typeof ${key}`), "function", `${key} in ${name}`);
        }
    }
});

test("letting go of brake or spinback leaves no speed behind for the next platter touch", () => {
    for (const note of [0x56, 0x57]) {
        const m = load();
        pad(m, note, 127);
        m.set("[Channel1]", "scratch2", -16);
        pad(m, note, 0);
        assert.ok(m.calls.some(([k, deck, on]) => k === "brake" && deck === 1 && on === false));
        assert.equal(m.get("[Channel1]", "scratch2"), 0);
    }
});

test("spinback is a brake that starts backwards and slows: Mixxx's own spinback only speeds up", () => {
    const m = load();
    pad(m, 0x57, 127);
    assert.deepEqual(m.calls, [["brake", 1, true, 40, -10]]);
    assert.ok(!m.calls.some(([k]) => k === "spinback"));
});

test("a brake or spinback that ran to a standstill plays again on release, if the deck was playing", () => {
    for (const note of [0x56, 0x57]) {
        for (const playing of [1, 0]) {
            const m = load();
            m.set("[Channel2]", "play", playing);
            pad(m, note, 127, 2);
            m.set("[Channel2]", "play", 0);  // Mixxx pauses the deck once it has stopped
            pad(m, note, 0, 2);
            assert.equal(m.get("[Channel2]", "play"), playing);
            assert.equal(m.get("[Channel1]", "play"), 0);
        }
    }
});

test("sampler pads: deck 1 plays slots 1-8 and deck 2 slots 9-16, and the lights follow", () => {
    for (const deck of [0, 1]) {
        for (let pad = 0; pad < 8; pad++) {
            const group = `[Sampler${deck * 8 + pad + 1}]`, status = 0x97 + deck * 2, note = 0x30 + pad;
            assert.deepEqual(bound(status, note), [`${group} PioneerDDJFLX4.samplerPadPressed`]);
            assert.deepEqual(bound(status + 1, note), [`${group} PioneerDDJFLX4.samplerPadShiftPressed`]);
            assert.deepEqual(bound(status, note, 1), [`${group} track_loaded`]);
            assert.deepEqual(bound(status + 1, note, 1), [`${group} track_loaded`]);
            const m = load();
            m.set(group, "track_loaded", 1);
            m.run(`PioneerDDJFLX4.samplerLedUpdate(1, "${group}", "track_loaded")`);
            assert.deepEqual([m.light(status, note), m.light(status + 1, note)], [0x7F, 0x7F], group);
            // Nothing else lit: not the pad the same slot had in Basic.
            for (const other of [0x97, 0x98, 0x99, 0x9A]) {
                for (let n = 0x30; n < 0x38; n++) {
                    const own = n === note && (other === status || other === status + 1);
                    if (!own) assert.equal(m.light(other, n), 0, group);
                }
            }
            m.set(group, "play", 1);
            m.run(`PioneerDDJFLX4.samplerLedUpdate(1, "${group}", "play")`);
            m.set(group, "play", 0);
            m.flush(); // the blink timer sees that it stopped
            assert.deepEqual([m.light(status, note), m.light(status + 1, note)], [0x7F, 0x7F], `${group} stopped`);
            m.set(group, "track_loaded", 0);
            m.run(`PioneerDDJFLX4.samplerLedUpdate(0, "${group}", "track_loaded")`);
            assert.deepEqual([m.light(status, note), m.light(status + 1, note)], [0, 0], `${group} empty`);
        }
    }
});

test("beat jump pads jump 1, 2, 4, 8 beats; SHIFT + pad 7 halves and pad 8 doubles them, per deck", () => {
    const m = load(), g = "[Channel1]";
    const jumps = (group = g) => {
        const out = [];
        for (let pad = 0; pad < 8; pad++) {
            m.run(`FLXPadRekordbox.beatJumpPad(0, ${0x20 + pad}, 127, 0x97, "${group}")`);
            m.run(`FLXPadRekordbox.beatJumpPad(0, ${0x20 + pad}, 0, 0x97, "${group}")`);
            out.push(m.get(group, "beatjump"));
        }
        return out;
    };
    const size = (note, times = 1) => {
        for (let i = 0; i < times; i++) {
            m.run(`FLXPadRekordbox.beatJumpSize(0, ${note}, 127, 0x98, "${g}")`);
            m.run(`FLXPadRekordbox.beatJumpSize(0, ${note}, 0, 0x98, "${g}")`);
        }
    };
    assert.deepEqual(jumps(), [-1, 1, -2, 2, -4, 4, -8, 8]);
    size(0x27);
    assert.deepEqual(jumps(), [-2, 2, -4, 4, -8, 8, -16, 16]);
    assert.deepEqual(jumps("[Channel2]"), [-1, 1, -2, 2, -4, 4, -8, 8], "the other deck keeps its own");
    size(0x27, 10);
    assert.deepEqual(jumps(), [-16, 16, -32, 32, -64, 64, -128, 128], "largest");
    size(0x26, 20);
    assert.deepEqual(jumps(), [-0.125, 0.125, -0.25, 0.25, -0.5, 0.5, -1, 1], "smallest");
    size(0x27, 3);
    assert.deepEqual(jumps(), [-1, 1, -2, 2, -4, 4, -8, 8]);
});

test("key shift: SHIFT + pad 7 raises and pad 8 lowers what the pads are set to, and the light follows", () => {
    const m = load(), g = "[Channel1]";
    const pitches = () => {
        const out = [];
        for (let pad = 0; pad < 8; pad++) {
            m.run(`PioneerDDJFLX4.pitchPadPressed(0, ${0x70 + pad}, 127, 0x97, "${g}")`);
            out.push(m.get(g, "pitch_adjust"));
        }
        return out;
    };
    const move = (pad, times = 1) => {
        for (let i = 0; i < times; i++) {
            m.run(`PioneerDDJFLX4.pitchPadShiftPressed(0, ${0x70 + pad}, 127, 0x98, "${g}")`);
            m.run(`PioneerDDJFLX4.pitchPadShiftPressed(0, ${0x70 + pad}, 0, 0x98, "${g}")`);
        }
    };
    const lit = () => [0, 1, 2, 3, 4, 5, 6, 7].filter((pad) => m.light(0x97, 0x70 + pad) > 0);
    assert.deepEqual(pitches(), [4, 5, 6, 7, 0, 1, 2, 3]);
    for (let pad = 0; pad < 6; pad++) move(pad);
    assert.deepEqual(pitches(), [4, 5, 6, 7, 0, 1, 2, 3], "SHIFT + pads 1-6 do nothing");
    m.set(g, "pitch_adjust", 2);
    move(6);
    assert.equal(m.get(g, "pitch_adjust"), 2, "the deck's key stays");
    assert.deepEqual(lit(), [5], "pad 6 is now +2");
    assert.deepEqual(pitches(), [5, 6, 7, 8, 1, 2, 3, 4]);
    move(7, 2);
    assert.deepEqual(pitches(), [3, 4, 5, 6, -1, 0, 1, 2]);
    move(6, 30);
    assert.deepEqual(pitches(), [9, 10, 11, 12, 5, 6, 7, 8], "no higher than +12");
    move(7, 30);
    assert.deepEqual(pitches(), [-8, -7, -6, -5, -12, -11, -10, -9], "no lower than -12");
    m.run(`PioneerDDJFLX4.pitchPadShiftPressed(0, 0x76, 127, 0x9A, "[Channel2]")`);
    assert.equal(m.run(`FLXPadRekordbox.semitone("keyShift", "[Channel1]", 4)`), -12, "deck 2's SHIFT pad leaves deck 1");
    assert.equal(m.run(`FLXPadRekordbox.semitone("keyShift", "[Channel2]", 4)`), 1);
    assert.equal(m.run(`FLXPadRekordbox.semitone("keyboard", "[Channel2]", 4)`), 0, "KEYBOARD has its own");
});

test("keyboard: an empty pad sets a hot cue, a set pad chooses it, then the pads play it at their pitch", () => {
    const m = load(), g = "[Channel1]";
    const pad = (n, value = 127, shift = false) => m.run(
        `PioneerDDJFLX4.keyboardPad${shift ? "Shift" : ""}Pressed(0, ${0x40 + n}, ${value}, ${shift ? 0x98 : 0x97}, "${g}")`);
    m.set(g, "track_loaded", 1);
    m.run(`PioneerDDJFLX4.padModeKeyPressed(0, 0x69, 127, 0x90, "[PadMode]")`);
    pad(2); pad(2, 0);
    assert.deepEqual(m.calls.filter(([, k]) => k.startsWith("hotcue_")), [[g, "hotcue_3_set", 1]], "sets, plays nothing");
    assert.equal(m.run(`PioneerDDJFLX4.keyboardHotcue["${g}"]`), 0, "not chosen yet");
    m.set(g, "hotcue_3_status", 1);
    pad(2); pad(2, 0);
    assert.equal(m.run(`PioneerDDJFLX4.keyboardHotcue["${g}"]`), 3, "the second press chooses it");
    assert.equal(m.get(g, "hotcue_3_activate"), 0, "and plays nothing");
    pad(0);
    assert.deepEqual([m.get(g, "pitch_adjust"), m.get(g, "hotcue_3_activate")], [4, 1]);
    pad(0, 0);
    assert.equal(m.get(g, "hotcue_3_activate"), 0);
    // SHIFT + pads 1-6 neither choose nor delete; 7 raises and 8 lowers the pitches.
    m.set(g, "hotcue_1_status", 1);
    const before = m.calls.length;
    for (let n = 0; n < 6; n++) { pad(n, 127, true); pad(n, 0, true); }
    assert.equal(m.calls.length, before);
    assert.equal(m.run(`PioneerDDJFLX4.keyboardHotcue["${g}"]`), 3);
    pad(6, 127, true); pad(6, 0, true);
    pad(4);
    assert.equal(m.get(g, "pitch_adjust"), 1, "pad 5 is +1 after SHIFT + pad 7");
    pad(4, 0);
    pad(7, 127, true); pad(7, 127, true);
    pad(4);
    assert.equal(m.get(g, "pitch_adjust"), -1, "and -1 after SHIFT + pad 8 twice");
    pad(4, 0);
    assert.equal(m.run(`FLXPadRekordbox.semitone("keyShift", "${g}", 4)`), 0, "KEY SHIFT keeps its own");
    // SHIFT + HOT CUE (the KEYBOARD button again) lets you choose again.
    m.run(`PioneerDDJFLX4.padModeKeyPressed(0, 0x69, 127, 0x90, "[PadMode]")`);
    assert.equal(m.run(`PioneerDDJFLX4.keyboardHotcue["${g}"]`), 0);
    pad(0); pad(0, 0);
    assert.equal(m.run(`PioneerDDJFLX4.keyboardHotcue["${g}"]`), 1);
});

test("SHIFT + CUE/LOOP CALL right saves in cue standby or in a loop; left deletes the cue just called", () => {
    const m = load(), g = "[Channel1]";
    const save = () => m.run(`FLXPadRekordbox.cueSave(0, 0x3D, 127, 0x90, "${g}"); FLXPadRekordbox.cueSave(0, 0x3D, 0, 0x90, "${g}")`);
    const remove = () => m.run(`FLXPadRekordbox.cueDelete(0, 0x3E, 127, 0x90, "${g}"); FLXPadRekordbox.cueDelete(0, 0x3E, 0, 0x90, "${g}")`);
    const hot = () => m.calls.filter(([, k]) => /^hotcue_\d+_(set|clear)$/.test(k)).map(([, k]) => k);
    m.set(g, "track_loaded", 1);
    m.set(g, "track_samples", 1000000);
    m.set(g, "track_samplerate", 44100);
    m.set(g, "cue_point", 500000);
    m.set(g, "playposition", 0.5);
    for (let cue = 1; cue <= 36; cue++) m.set(g, `hotcue_${cue}_position`, -1);
    m.set(g, "hotcue_1_status", 1);
    m.set(g, "hotcue_1_position", 100000);
    m.set(g, "play", 1);
    save();
    assert.deepEqual(hot(), [], "playing without a loop saves nothing");
    m.set(g, "play", 0);
    m.set(g, "playposition", 0.6);
    save();
    assert.deepEqual(hot(), [], "paused away from the cue point saves nothing");
    m.set(g, "playposition", 0.5);
    save();
    assert.deepEqual(hot(), ["hotcue_2_set"], "cue standby saves into the first free hot cue");
    m.set(g, "hotcue_2_status", 1);
    m.set(g, "hotcue_2_position", 500000);
    m.set(g, "play", 1);
    m.set(g, "loop_enabled", 1);
    save();
    assert.deepEqual(hot(), ["hotcue_2_set", "hotcue_3_set"], "a running loop is saved");
    for (let cue = 3; cue <= 8; cue++) m.set(g, `hotcue_${cue}_status`, 1);
    save();
    assert.equal(hot().length, 2, "with all eight in use nothing is saved");
    m.set(g, "loop_enabled", 0);

    remove();
    assert.equal(hot().length, 2, "nothing was called up, so nothing is deleted");
    // The stub does not move the deck, so each call is followed by where Mixxx would put it.
    const call = (side, lands) => {
        m.run(`PioneerDDJFLX4.cueLoopCall${side}(0, 0x53, 127, 0x90, "${g}")`);
        m.set(g, "playposition", lands);
    };
    m.set(g, "play", 0);
    m.set(g, "playposition", 0.3);
    call("Right", 0.5); // calls hot cue 2
    m.set(g, "playposition", 0.52);
    remove();
    assert.equal(hot().length, 2, "a deck that has moved off the called cue keeps it");
    m.set(g, "playposition", 0.3);
    call("Right", 0.5);
    m.set(g, "play", 1);
    remove();
    assert.equal(hot().length, 2, "and so does one that plays");
    m.set(g, "play", 0);
    m.set(g, "playposition", 0.3);
    call("Right", 0.5);
    remove();
    assert.deepEqual(hot().slice(2), ["hotcue_2_clear"]);
    remove();
    assert.equal(hot().length, 3, "only once");
    call("Left", 0.1); // calls hot cue 1
    m.set(g, "hotcue_1_position", 200000); // set again somewhere else since
    m.set(g, "playposition", 0.2);
    remove();
    assert.equal(hot().length, 3, "a pad set again since it was called is kept");
    call("Left", 0.2);
    m.run(`FLXPadRekordbox.trackLoaded(1, "${g}")`);
    remove();
    assert.equal(hot().length, 3, "another track has no called-up cue");
});

test("fader start plays a paused deck from its cue point, and the way back returns a playing one to it", () => {
    const m = load(), g = "[Channel2]";
    const start = (value = 127) => m.run(`FLXPadRekordbox.faderStart(0, 0x66, ${value}, 0x91, "${g}")`);
    const back = (value = 127) => m.run(`FLXPadRekordbox.faderStop(0, 0x52, ${value}, 0x91, "${g}")`);
    start();
    back();
    assert.deepEqual(m.calls, [], "no track, not playing: nothing");
    m.set(g, "track_loaded", 1);
    start(0);
    start();
    assert.deepEqual(m.calls, [[g, "cue_gotoandplay", 1]]);
    m.set(g, "play", 1);
    start();
    assert.equal(m.calls.length, 1, "a playing deck is left alone");
    back(0);
    back();
    assert.deepEqual(m.calls.slice(1), [[g, "cue_gotoandstop", 1]]);
});

test("IN and OUT in a loop hand that end to the jog; outside a loop they set the loop", () => {
    const m = load(), g = "[Channel2]";
    const press = (name, note) => m.run(
        `PioneerDDJFLX4.${name}(1, ${note}, 127, 0x91, "${g}"); PioneerDDJFLX4.${name}(1, ${note}, 0, 0x91, "${g}")`);
    const adjusting = () => [m.run("PioneerDDJFLX4.loopAdjustIn[1]"), m.run("PioneerDDJFLX4.loopAdjustOut[1]"),
        m.run("PioneerDDJFLX4.loopAdjustIn[0]"), m.run("PioneerDDJFLX4.loopAdjustOut[0]")];
    m.set(g, "track_loaded", 1);
    press("loopInPressed", 0x10);
    press("loopOutPressed", 0x11);
    assert.deepEqual(m.calls.map(([, k]) => k), ["loop_in", "loop_out"]);
    m.set(g, "loop_enabled", 1);
    m.set(g, "loop_start_position", 1000);
    m.set(g, "loop_end_position", 9000);
    press("loopInPressed", 0x10);
    assert.deepEqual(adjusting(), [true, false, false, false]);
    m.run(`PioneerDDJFLX4.jogTurn(1, 0x21, 66, 0xB1, "${g}")`);
    assert.deepEqual([m.get(g, "loop_start_position"), m.get(g, "loop_end_position")], [1100, 9000]);
    press("loopOutPressed", 0x11);
    assert.deepEqual(adjusting(), [false, true, false, false]);
    m.run(`PioneerDDJFLX4.jogTurn(1, 0x21, 62, 0xB1, "${g}")`);
    assert.deepEqual([m.get(g, "loop_start_position"), m.get(g, "loop_end_position")], [1100, 8900]);
    press("loopOutPressed", 0x11);
    assert.deepEqual(adjusting(), [false, false, false, false], "pressed again, the jog is itself again");
    assert.equal(m.calls.filter(([, k]) => k === "loop_in" || k === "loop_out").length, 2, "the loop was not set again");
    m.run(`FLXPadRekordbox.nothing(1, 0x4C, 127, 0x91, "${g}")`);
    assert.deepEqual(adjusting(), [false, false, false, false]);
});

test("a set hot cue pressed on a paused deck starts playback, and it goes on after the release", () => {
    const m = load(), g = "[Channel1]";
    m.set(g, "hotcue_1_status", 1);
    m.run(`PioneerDDJFLX4.hotcuePad(0, 0x00, 127, 0x97, "${g}")`);
    assert.deepEqual([m.get(g, "hotcue_1_goto"), m.get(g, "play")], [1, 1]);
    m.run(`PioneerDDJFLX4.hotcuePad(0, 0x00, 0, 0x97, "${g}")`);
    assert.equal(m.get(g, "play"), 1);
    assert.equal(m.run(`PioneerDDJFLX4._hotcuePreview["${g}"]`), 0);
});

test("starting up readies each deck's brake and spinback, which Mixxx leaves unset until a scratch", () => {
    const m = load();
    m.run("PioneerDDJFLX4.init()");
    for (const deck of [1, 2]) {
        const mine = m.scratches.filter(([, d]) => d === deck);
        assert.deepEqual(mine.map(([what]) => what), ["enable", "disable"]);
        assert.equal(mine[0].at(-1), false);  // no ramp: the deck's speed is left alone
        assert.equal(mine[1][2], false);
    }
});
