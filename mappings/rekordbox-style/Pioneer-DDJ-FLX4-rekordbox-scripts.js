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
// Whether the deck played when its brake or spinback pad went down.
FLXPadRekordbox.wasPlaying = {};
// Spinback: the speed it starts at, and how quickly it slows (Mixxx's brake factor). With these it
// runs back about four seconds of music in just under a second, then stands still.
FLXPadRekordbox.spinbackRate = -10;
FLXPadRekordbox.spinbackFactor = 40;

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
    } else if (fx.brake || fx.spinback) {
        FLXPadRekordbox.wasPlaying[group] = engine.getValue(group, "play") > 0;
        if (fx.brake) {
            engine.brake(deck, true);
        } else {
            // Not engine.spinback(): in Mixxx 2.6 it spins faster and faster for as long as it is
            // held. A brake that starts backwards is a spinback that slows to a stop.
            engine.brake(deck, true, FLXPadRekordbox.spinbackFactor, FLXPadRekordbox.spinbackRate);
        }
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
        engine.brake(deck, false);
        // Mixxx keeps the last speed in scratch2, and the next platter touch can play it for a
        // moment: after a spinback that throws the deck back by seconds.
        engine.setValue(group, "scratch2", 0);
        // Mixxx pauses the deck once it has come to a stop. The pads only act while held.
        if (FLXPadRekordbox.wasPlaying[group]) {
            engine.setValue(group, "play", 1);
        }
        FLXPadRekordbox.wasPlaying[group] = false;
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
        FLXPadRekordbox.called[group] = {cue: best, position: bestPosition};
    }
};

// The hot cue last called up with CUE/LOOP CALL, per deck: the one SHIFT + CALL left deletes.
FLXPadRekordbox.called = {};

// Whether a paused deck stands on this place, in samples, to within 10 ms.
FLXPadRekordbox.pausedAt = function(group, samples) {
    const now = engine.getValue(group, "playposition") * engine.getValue(group, "track_samples");
    const margin = engine.getValue(group, "track_samplerate") * 2 * 0.01; // stereo samples
    return engine.getValue(group, "play") === 0 && Math.abs(now - samples) <= margin;
};

// SHIFT + CUE/LOOP CALL left "Deletes the called-up cue point or loop points" (manual p.16).
// Only while the deck still waits on it: nothing is deleted once the deck has played or moved
// on, or if that pad has been cleared or set again since it was called.
FLXPadRekordbox.cueDelete = function(_channel, _control, value, _status, group) {
    const called = FLXPadRekordbox.called[group];
    if (value !== 0x7F || !called) { return; }
    delete FLXPadRekordbox.called[group];
    if (engine.getValue(group, "hotcue_" + called.cue + "_position") === called.position
        && FLXPadRekordbox.pausedAt(group, called.position)) {
        script.triggerControl(group, "hotcue_" + called.cue + "_clear");
    }
};

// SHIFT + CUE/LOOP CALL right: "During cue standby, saves the cue point. During loop playback,
// saves the loop" (manual p.17), here into the first free of the eight hot cues. Cue standby is
// a deck paused on its cue point; in any other state nothing is saved.
FLXPadRekordbox.cueSave = function(_channel, _control, value, _status, group) {
    if (value !== 0x7F || engine.getValue(group, "track_loaded") !== 1) { return; }
    const looping = engine.getValue(group, "loop_enabled") > 0;
    if (!looping && !FLXPadRekordbox.pausedAt(group, engine.getValue(group, "cue_point"))) { return; }
    for (let cue = 1; cue <= 8; cue++) {
        if (engine.getValue(group, "hotcue_" + cue + "_status") === 0) {
            // Mixxx stores the loop instead of the position while a loop is playing.
            script.triggerControl(group, "hotcue_" + cue + "_set");
            return;
        }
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

// A set hot cue pressed on a paused deck: "Playback starts from the Hot Cue point" (manual p.56).
PioneerDDJFLX4.HOTCUE_STOPPED_MODE = "play";

// SAMPLER: deck 1's pads play slots 1-8 and deck 2's slots 9-16 (manual p.62). The XML binds the
// pads; this is the light: off when empty, lit when loaded, blinking while playing.
PioneerDDJFLX4.samplerLedUpdate = function(_value, group) {
    const found = group.match(script.samplerRegEx);
    const slot = found ? parseInt(found[1], 10) : 0;
    if (slot < 1 || slot > 16) { return; }
    const status = slot <= 8 ? 0x97 : 0x99;
    const note = 0x30 + (slot - 1) % 8;
    if (engine.getValue(group, "track_loaded") === 1 && engine.getValue(group, "play") === 1) {
        PioneerDDJFLX4.startSamplerBlink(status, note, group);
        return;
    }
    PioneerDDJFLX4.stopSamplerBlink(status, note);
    const light = engine.getValue(group, "track_loaded") === 1 ? 0x7F : 0;
    midi.sendShortMsg(status, note, light);
    midi.sendShortMsg(status + 1, note, light); // the same pad with SHIFT held
};

// BEAT JUMP: pads 1-8 jump 1, 2, 4 and 8 beats back and forward. SHIFT + pad 7 makes all four
// sizes smaller and SHIFT + pad 8 larger (manual p.60). The manual does not say by how much: here
// one press halves or doubles them, between rekordbox's smallest and largest sizes in beats, 1/8
// and 128 (rekordbox manual p.164), and each deck has its own.
FLXPadRekordbox.jumpSize = {"[Channel1]": 1, "[Channel2]": 1}; // beats on pads 1 and 2

FLXPadRekordbox.beatJumpPad = function(_channel, control, value, _status, group) {
    if (value !== 0x7F) { return; }
    const pad = control - 0x20;
    const beats = FLXPadRekordbox.jumpSize[group] * Math.pow(2, pad >> 1);
    engine.setValue(group, "beatjump", pad % 2 ? beats : -beats);
};

FLXPadRekordbox.beatJumpSize = function(_channel, control, value, _status, group) {
    if (value !== 0x7F) { return; }
    const size = FLXPadRekordbox.jumpSize[group] * (control === 0x27 ? 2 : 0.5);
    FLXPadRekordbox.jumpSize[group] = Math.min(Math.max(size, 0.125), 16);
};

// KEY SHIFT and KEYBOARD: the pads are +4 +5 +6 +7 / 0 +1 +2 +3 semitones. SHIFT + pad 7 raises
// and SHIFT + pad 8 lowers what all eight are set to (manual p.63 and p.65). The manual does not
// say by how much: here by one semitone a press, within rekordbox's -12 to +12 (rekordbox manual
// p.165), and each deck and each of the two modes has its own.
FLXPadRekordbox.keyOffset = {
    keyShift: {"[Channel1]": 0, "[Channel2]": 0},
    keyboard: {"[Channel1]": 0, "[Channel2]": 0},
};

FLXPadRekordbox.semitone = function(mode, group, pad) {
    return PioneerDDJFLX4._keyShiftPadToSemitone(pad) + FLXPadRekordbox.keyOffset[mode][group];
};

// Pad 7 (index 6) up, pad 8 down; true if the pad was one of the two.
FLXPadRekordbox.moveKeys = function(mode, group, pad) {
    if (pad !== 6 && pad !== 7) { return false; }
    const offset = FLXPadRekordbox.keyOffset[mode][group] + (pad === 6 ? 1 : -1);
    FLXPadRekordbox.keyOffset[mode][group] = Math.min(Math.max(offset, -12), 5); // pads 5 and 4 stay in range
    return true;
};

PioneerDDJFLX4.pitchPadPressed = function(_channel, control, value, _status, group) {
    if (value !== 0x7F) { return; }
    const pad = control - PioneerDDJFLX4.pitchPadsFirstControl;
    engine.setValue(group, "pitch_adjust", FLXPadRekordbox.semitone("keyShift", group, pad));
};

PioneerDDJFLX4.pitchPadShiftPressed = function(_channel, control, value, _status, group) {
    if (value !== 0x7F) { return; }
    if (FLXPadRekordbox.moveKeys("keyShift", group, control - PioneerDDJFLX4.pitchPadsFirstControl)) {
        PioneerDDJFLX4.pitchAdjusted(0, group);
    }
};

// The KEY SHIFT pad that is set to the deck's present key shift is lit.
PioneerDDJFLX4.pitchAdjusted = function(_value, group) {
    const now = Math.round(engine.getValue(group, "pitch_adjust"));
    for (let pad = 0; pad < 8; pad++) {
        const light = FLXPadRekordbox.semitone("keyShift", group, pad) === now ? 0x7F : 0;
        PioneerDDJFLX4.pitchPadsModesStatus[group].forEach(function(status) {
            midi.sendShortMsg(status, PioneerDDJFLX4.pitchPadsFirstControl + pad, light);
        });
    }
};

// KEYBOARD (manual p.62-63). The first pad pressed chooses its hot cue; a pad without one sets
// it where the deck is, and the next press chooses it. After that the pads play the chosen cue
// at their pitches. SHIFT + HOT CUE lets you choose again (Basic already does that).
// SHIFT + pads 1-6 do nothing: the manual says they delete the hot cue, the hardware diagram
// shows nothing there.
PioneerDDJFLX4.keyboardPadPressed = function(_channel, control, value, _status, group) {
    const chosen = PioneerDDJFLX4.keyboardHotcue[group];
    if (value === 0 && chosen) {
        engine.setValue(group, "hotcue_" + chosen + "_activate", 0);
        return;
    }
    const pad = control - 0x40;
    if (value !== 0x7F || PioneerDDJFLX4.padMode[group] !== PioneerDDJFLX4.PADMODE.KEYBOARD || pad < 0 || pad > 7) {
        return;
    }
    if (chosen && engine.getValue(group, "hotcue_" + chosen + "_status") > 0) {
        engine.setValue(group, "pitch_adjust", FLXPadRekordbox.semitone("keyboard", group, pad));
        engine.setValue(group, "hotcue_" + chosen + "_activate", 1);
        return;
    }
    const cue = PioneerDDJFLX4._hotcueNumberFromPad(group, pad);
    if (engine.getValue(group, "hotcue_" + cue + "_status") > 0) {
        PioneerDDJFLX4.keyboardHotcue[group] = cue;
    } else {
        PioneerDDJFLX4.keyboardHotcue[group] = 0;
        if (engine.getValue(group, "track_loaded") === 1) {
            script.triggerControl(group, "hotcue_" + cue + "_set");
        }
    }
    PioneerDDJFLX4.updateKeyboardLeds(group);
};

PioneerDDJFLX4.keyboardPadShiftPressed = function(_channel, control, value, _status, group) {
    if (value !== 0x7F || PioneerDDJFLX4.padMode[group] !== PioneerDDJFLX4.PADMODE.KEYBOARD) { return; }
    FLXPadRekordbox.moveKeys("keyboard", group, control - 0x40);
};

// IN and OUT during a loop: "Adjusts the loop in point using the jog wheel" and the same for the
// out point (manual p.15-16). Pressed again, or five seconds after the last turn, the jog is
// itself again. With SHIFT they do nothing (hardware diagram p.2).
FLXPadRekordbox.basicLoopIn = PioneerDDJFLX4.loopInPressed;
FLXPadRekordbox.basicLoopOut = PioneerDDJFLX4.loopOutPressed;

PioneerDDJFLX4.loopInPressed = function(channel, control, value, status, group) {
    if (engine.getValue(group, "loop_enabled") > 0) {
        PioneerDDJFLX4.toggleLoopAdjustIn(script.deckFromGroup(group) - 1, control, value, status, group);
    } else {
        FLXPadRekordbox.basicLoopIn(channel, control, value, status, group);
    }
};

PioneerDDJFLX4.loopOutPressed = function(channel, control, value, status, group) {
    if (engine.getValue(group, "loop_enabled") > 0) {
        PioneerDDJFLX4.toggleLoopAdjustOut(script.deckFromGroup(group) - 1, control, value, status, group);
    } else {
        FLXPadRekordbox.basicLoopOut(channel, control, value, status, group);
    }
};

FLXPadRekordbox.nothing = function() {};

// Fader start (manual p.67). With SHIFT held the board sends 9n 66 when a channel fader leaves the
// bottom, or the crossfader a deck's far edge: "Playback starts from the cue point". It sends
// 9n 52 when the fader is back there: "the track instantly jumps back to the cue point and
// playback pauses". The manual speaks of a paused deck for the first and a playing one for the
// second; in the other state nothing happens here.
FLXPadRekordbox.faderStart = function(_channel, _control, value, _status, group) {
    if (value === 0x7F && engine.getValue(group, "track_loaded") === 1 && engine.getValue(group, "play") === 0) {
        script.triggerControl(group, "cue_gotoandplay");
    }
};

FLXPadRekordbox.faderStop = function(_channel, _control, value, _status, group) {
    if (value === 0x7F && engine.getValue(group, "play") > 0) {
        script.triggerControl(group, "cue_gotoandstop");
    }
};

// BROWSE press: "Moves the cursor between the tree view and track list each time you press the
// button. If the cursor is pointed to a folder, the folder opens." With SHIFT: "the folder
// closes" (manual p.13). Mixxx does not tell a script what the cursor is on, so from the tree
// the press also sends the arrow key that opens (right) or closes (left) a folder there. Those
// keys do more than rekordbox does: right on an open folder goes to its first entry, and left on
// anything but an open folder goes to the folder it is in.
FLXPadRekordbox.basicBrowsePress = PioneerDDJFLX4.browsePress;
PioneerDDJFLX4.browsePress = function(channel, control, value, status, group) {
    if (value === 0x7F && engine.getValue("[Library]", "focused_widget") === 2) {
        script.triggerControl("[Library]", control === 0x42 ? "MoveLeft" : "MoveRight");
    }
    FLXPadRekordbox.basicBrowsePress(channel, control === 0x42 ? 0x41 : control, value, status, group);
};

// A new track has no called-up cue.
FLXPadRekordbox.trackLoaded = function(_value, group) {
    delete FLXPadRekordbox.called[group];
};

FLXPadRekordbox.basicInit = PioneerDDJFLX4.init;
PioneerDDJFLX4.init = function() {
    FLXPadRekordbox.basicInit.apply(PioneerDDJFLX4, arguments);
    ["[Channel1]", "[Channel2]"].forEach(function(group) {
        engine.makeConnection(group, "track_loaded", FLXPadRekordbox.trackLoaded);
    });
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
