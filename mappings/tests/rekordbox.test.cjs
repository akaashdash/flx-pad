// Run: node --test mappings/tests/
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const dist = path.join(__dirname, "..", "dist");

// A stand-in for Mixxx: controls are a plain map, one-shot timers run when flushed.
function load() {
    const values = new Map(), calls = [], timers = new Map();
    let nextTimer = 1;
    const get = (g, k) => values.get(`${g} ${k}`) ?? 0;
    const engine = {
        getValue: get,
        setValue: (g, k, v) => { values.set(`${g} ${k}`, v); calls.push([g, k, v]); },
        getParameter: get, setParameter: (g, k, v) => engine.setValue(g, k, v),
        beginTimer: (_ms, fn) => { timers.set(nextTimer, fn); return nextTimer++; },
        stopTimer: (id) => timers.delete(id),
        brake: (deck, on) => calls.push(["brake", deck, on]),
        spinback: (deck, on) => calls.push(["spinback", deck, on]),
        makeConnection: () => ({trigger() {}, disconnect() {}}),
        softTakeover() {}, softTakeoverIgnoreNextValue() {}, softStart() {}, scratchEnable() {},
        scratchDisable() {}, scratchTick() {}, isScratching: () => false, trigger() {},
    };
    const script = {
        deckFromGroup: (g) => Number(g.match(/Channel(\d)/)[1]),
        triggerControl: (g, k) => calls.push([g, k, 1]),
        absoluteLin: (v) => v, toggleControl() {},
    };
    const context = vm.createContext({
        engine, script, midi: {sendShortMsg() {}, sendSysexMsg() {}}, components: {}, console, print() {},
    });
    for (const file of ["Pioneer-DDJ-FLX4-2.0.script.js", "Pioneer-DDJ-FLX4-rekordbox-scripts.js"]) {
        vm.runInContext(fs.readFileSync(path.join(dist, file), "utf8"), context, {filename: file});
    }
    const run = (code) => vm.runInContext(code, context);
    const flush = () => { for (const [id, fn] of [...timers]) { timers.delete(id); fn(); } };
    return {run, flush, calls, get, script, set: (g, k, v) => values.set(`${g} ${k}`, v)};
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
    assert.equal(press(0x41), 2);
    assert.equal(press(0x42), 3);
    assert.equal(press(0x42), 2);
    assert.equal(press(0x41), 3);
});

test("the rekordbox XML binds SHIFT + PLAY to play/pause and BEAT JUMP pads 7 and 8 to 8 beats", () => {
    const xml = fs.readFileSync(path.join(dist, "Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml"), "utf8");
    const inputs = xml.split("</controls>")[0];
    const key = (status, note) => {
        const found = [...inputs.matchAll(/<key>([^<]*)<\/key>\s*<status>(0x\w+)<\/status>\s*<midino>(0x\w+)<\/midino>/g)]
            .filter(([, , s, n]) => Number(s) === status && Number(n) === note).map(([, k]) => k);
        assert.equal(found.length, 1, `${status.toString(16)} ${note.toString(16)}`);
        return found[0];
    };
    for (const deck of [0, 1]) {
        assert.equal(key(0x90 + deck, 0x0E), "PioneerDDJFLX4.playPressed");
        assert.equal(key(0x90 + deck, 0x0B), "PioneerDDJFLX4.playPressed");
        assert.equal(key(0x97 + deck * 2, 0x26), "beatjump_8_backward");
        assert.equal(key(0x97 + deck * 2, 0x27), "beatjump_8_forward");
        assert.equal(key(0x97 + deck * 2, 0x24), "beatjump_4_backward");
    }
    assert.ok(!inputs.includes("reverseroll") && !inputs.includes("beatjump_32"));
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
    for (const [note, name] of [[0x56, "brake"], [0x57, "spinback"]]) {
        const m = load();
        pad(m, note, 127);
        m.set("[Channel1]", "scratch2", -16);
        pad(m, note, 0);
        assert.ok(m.calls.some(([k, deck, on]) => k === name && deck === 1 && on === false));
        assert.equal(m.get("[Channel1]", "scratch2"), 0);
    }
});
