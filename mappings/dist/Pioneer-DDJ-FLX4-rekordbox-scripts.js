// rekordbox-style overrides, loaded after ElHanko's Basic script (functionprefix="").
// Only the functions below differ from Basic.

var FLXPadRekordbox = {};

// Number that `loaded_effect` uses for each effect. NOT YET CONFIRMED in Mixxx: taken from the order
// of the visible effects in effects.xml. Hold PAD FX 1 pad 1; effect unit 2 should show Echo.
FLXPadRekordbox.effects = {
    tremolo: 2, reverb: 3, phaser: 5, flanger: 13, filter: 14, echo: 15, bitcrusher: 20,
};

// PAD FX bank 1 is pads 0x10-0x17, bank 2 is 0x50-0x57. Keep the names in step with the app's labels.
// `params` are Mixxx effect parameters in order: {parameter number: value}.
FLXPadRekordbox.padFx = {
    0x10: {effect: "echo", params: {1: 0.25, 2: 0.6, 4: 1}},
    0x11: {effect: "echo", params: {1: 0.5, 2: 0.6, 4: 1}},
    0x12: {effect: "echo", params: {1: 1, 2: 0.6, 4: 1}},
    0x13: {effect: "reverb", params: {1: 0.75, 4: 0.8}},
    0x14: {effect: "flanger", params: {1: 4, 5: 1}},
    0x15: {effect: "phaser", params: {1: 2, 5: 1}},
    0x16: {effect: "filter", params: {1: 800}},
    0x17: {effect: "bitcrusher", params: {1: 6, 2: 0.3}},
    0x50: {roll: "0.0625"},
    0x51: {roll: "0.125"},
    0x52: {roll: "0.25"},
    0x53: {roll: "0.5"},
    0x54: {effect: "tremolo", params: {1: 1, 2: 4}},
    0x55: {effect: "tremolo", params: {1: 1, 2: 2}},
    0x56: {brake: true},
    0x57: {spinback: true},
};

// Each deck gets its own effect unit, so Beat FX (unit 1) is left alone.
FLXPadRekordbox.units = {"[Channel1]": 2, "[Channel2]": 3};

// Pads currently held, per deck, newest last.
FLXPadRekordbox.held = {"[Channel1]": [], "[Channel2]": []};
FLXPadRekordbox.timers = {};

FLXPadRekordbox.unit = function(group) {
    return "[EffectRack1_EffectUnit" + FLXPadRekordbox.units[group] + "]";
};

FLXPadRekordbox.slot = function(group) {
    return "[EffectRack1_EffectUnit" + FLXPadRekordbox.units[group] + "_Effect1]";
};

FLXPadRekordbox.cancelTimer = function(group) {
    if (FLXPadRekordbox.timers[group]) {
        engine.stopTimer(FLXPadRekordbox.timers[group]);
        delete FLXPadRekordbox.timers[group];
    }
};

FLXPadRekordbox.start = function(group, pad) {
    const fx = FLXPadRekordbox.padFx[pad];
    const deck = script.deckFromGroup(group);
    if (fx.roll) {
        engine.setValue(group, "beatlooproll_" + fx.roll + "_activate", 1);
    } else if (fx.brake) {
        engine.brake(deck, true);
    } else if (fx.spinback) {
        engine.spinback(deck, true);
    } else {
        const slot = FLXPadRekordbox.slot(group);
        engine.setValue(slot, "loaded_effect", FLXPadRekordbox.effects[fx.effect]);
        // Loading is not immediate, and would overwrite parameters set right away.
        FLXPadRekordbox.cancelTimer(group);
        FLXPadRekordbox.timers[group] = engine.beginTimer(20, function() {
            delete FLXPadRekordbox.timers[group];
            Object.keys(fx.params).forEach(function(n) {
                engine.setValue(slot, "parameter" + n, fx.params[n]);
            });
            engine.setValue(slot, "enabled", 1);
            const unit = FLXPadRekordbox.unit(group);
            engine.setValue(unit, "mix", 1);
            engine.setValue(unit, "enabled", 1);
            // Route the unit to this deck only; Mixxx or the user may have assigned it elsewhere.
            ["[Channel1]", "[Channel2]", "[Master]", "[Headphone]"].forEach(function(other) {
                engine.setValue(unit, "group_" + other + "_enable", other === group ? 1 : 0);
            });
        }, true);
    }
};

FLXPadRekordbox.stop = function(group, pad) {
    const fx = FLXPadRekordbox.padFx[pad];
    const deck = script.deckFromGroup(group);
    if (fx.roll) {
        engine.setValue(group, "beatlooproll_" + fx.roll + "_activate", 0);
    } else if (fx.brake || fx.spinback) {
        engine[fx.brake ? "brake" : "spinback"](deck, false);
        // Mixxx keeps the last speed in scratch2, and the next platter touch can play it for a
        // moment: after a spinback that throws the deck back by seconds.
        engine.setValue(group, "scratch2", 0);
    } else {
        FLXPadRekordbox.cancelTimer(group);
        engine.setValue(FLXPadRekordbox.unit(group), "group_" + group + "_enable", 0);
        engine.setValue(FLXPadRekordbox.slot(group), "enabled", 0);
    }
};

// Held to apply: the newest held pad wins, and releasing it returns to the one before.
PioneerDDJFLX4.padFxPadPressed = function(_channel, control, value, _status, group) {
    const held = FLXPadRekordbox.held[group];
    const before = held[held.length - 1];
    const index = held.indexOf(control);
    if (value > 0) {
        if (index !== -1) { return; }
        held.push(control);
    } else {
        if (index === -1) { return; }
        held.splice(index, 1);
    }
    const after = held[held.length - 1];
    if (before !== after) {
        if (before !== undefined) { FLXPadRekordbox.stop(group, before); }
        if (after !== undefined) { FLXPadRekordbox.start(group, after); }
    }
    midi.sendShortMsg(0x97 + (script.deckFromGroup(group) - 1) * 2, control, value > 0 ? 0x7F : 0);
};

// BEAT arrows halve or double the focused effect's time. Which parameter is time depends on the
// effect; tremolo's is a rate, so it goes the other way. Effects without a time are left alone.
FLXPadRekordbox.scaleBeats = function(factor) {
    const unit = "[EffectRack1_EffectUnit1]";
    const focused = engine.getValue(unit, "focused_effect") || 1;
    const slot = "[EffectRack1_EffectUnit1_Effect" + focused + "]";
    const loaded = engine.getValue(slot, "loaded_effect");
    const ids = FLXPadRekordbox.effects;
    let parameter, scale;
    if (loaded === ids.echo || loaded === ids.flanger || loaded === ids.phaser) {
        parameter = "parameter1";
        scale = factor;
    } else if (loaded === ids.tremolo) {
        parameter = "parameter2";
        scale = 1 / factor;
    } else {
        return;
    }
    engine.setValue(slot, parameter, engine.getValue(slot, parameter) * scale);
};

// SHIFT + arrows move between effect slots, which the plain arrows did in Basic.
FLXPadRekordbox.focusLeft = PioneerDDJFLX4.beatFxLeftPressed;
FLXPadRekordbox.focusRight = PioneerDDJFLX4.beatFxRightPressed;

PioneerDDJFLX4.beatFxLeftPressed = function(_channel, _control, value) {
    if (value > 0) { FLXPadRekordbox.scaleBeats(0.5); }
};

PioneerDDJFLX4.beatFxRightPressed = function(_channel, _control, value) {
    if (value > 0) { FLXPadRekordbox.scaleBeats(2); }
};

// CUE/LOOP CALL: in a loop, halve or double it as before. Otherwise step through the hot cues,
// which stand in for rekordbox's memory cues.
FLXPadRekordbox.stepCue = function(group, direction) {
    const total = engine.getValue(group, "track_samples");
    const now = engine.getValue(group, "playposition") * total;
    const margin = engine.getValue(group, "track_samplerate") * 2 * 0.2; // 0.2 s of stereo samples
    let best = -1;
    let bestPosition = 0;
    for (let cue = 1; cue <= 36; cue++) {
        const position = engine.getValue(group, "hotcue_" + cue + "_position");
        if (position < 0 || (position - now) * direction <= margin) { continue; }
        if (best === -1 || (position - bestPosition) * direction < 0) {
            best = cue;
            bestPosition = position;
        }
    }
    if (best !== -1) {
        const playing = engine.getValue(group, "play") > 0;
        engine.setValue(group, "hotcue_" + best + (playing ? "_goto" : "_gotoandstop"), 1);
    }
};

FLXPadRekordbox.cueLoopCall = function(group, value, direction) {
    if (value !== 0x7F || engine.getValue(group, "track_loaded") !== 1) { return; }
    if (engine.getValue(group, "loop_enabled") > 0) {
        script.triggerControl(group, direction < 0 ? "loop_halve" : "loop_double", 50);
    } else {
        FLXPadRekordbox.stepCue(group, direction);
    }
};

PioneerDDJFLX4.cueLoopCallLeft = function(_channel, _control, value, _status, group) {
    FLXPadRekordbox.cueLoopCall(group, value, -1);
};

PioneerDDJFLX4.cueLoopCallRight = function(_channel, _control, value, _status, group) {
    FLXPadRekordbox.cueLoopCall(group, value, 1);
};

// BEAT SYNC: one press locks sync on, the next releases it. Holding sets the deck as leader.
PioneerDDJFLX4.syncPressed = function(_channel, _control, value, _status, group) {
    if (value !== 0x7F) { return; }
    engine.setValue(group, "sync_enabled", engine.getValue(group, "sync_enabled") > 0 ? 0 : 1);
};

PioneerDDJFLX4.syncLongPressed = function(_channel, _control, value, _status, group) {
    if (value !== 0x7F) { return; }
    engine.setValue(group, "sync_enabled", 1);
    engine.setValue(group, "sync_leader", 1);
};

// rekordbox tempo ranges: 6, 10, 16 % and WIDE.
PioneerDDJFLX4.tempoRanges = [0.06, 0.10, 0.16, 1.0];

// The board has eight hot cues per track and no banks (FLX4 manual p.56), so HOT CUE pressed
// again changes nothing.
PioneerDDJFLX4.hotcueBankCount = 1;
PioneerDDJFLX4.cycleHotcueBank = function() {};

// SHIFT + LOAD 2 enlarges the browser, and again brings the decks back (manual p.12).
// SHIFT + LOAD 1 is rekordbox's Related Tracks, which Mixxx does not have: it does nothing.
PioneerDDJFLX4.loadShiftPressed = function(_channel, control, value) {
    if (value === 0x7F && control === 0x7A) {
        script.toggleControl("[Master]", "maximize_library");
    }
};

// SHIFT + BROWSE press moves between the tree and the track list like the plain press (manual p.13).
FLXPadRekordbox.basicBrowsePress = PioneerDDJFLX4.browsePress;
PioneerDDJFLX4.browsePress = function(channel, control, value, status, group) {
    FLXPadRekordbox.basicBrowsePress(channel, control === 0x42 ? 0x41 : control, value, status, group);
};

FLXPadRekordbox.basicShutdown = PioneerDDJFLX4.shutdown;
PioneerDDJFLX4.shutdown = function() {
    Object.keys(FLXPadRekordbox.held).forEach(function(group) {
        const held = FLXPadRekordbox.held[group];
        if (held.length) { FLXPadRekordbox.stop(group, held[held.length - 1]); }
        FLXPadRekordbox.held[group] = [];
    });
    FLXPadRekordbox.basicShutdown.apply(PioneerDDJFLX4, arguments);
};
