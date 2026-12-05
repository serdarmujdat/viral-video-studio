# Changelog

## 0.6.0, 2026-12-04

`synth impact --param size=1.0 --param crack=0.5 --out hit.wav`: a new recipe for a body impact or melee hit. A sine thump gliding down toward 42 Hz that starts lower as size grows, a triangle knock swept 380 to 120 Hz over 60 ms, a 50 ms noise burst high-passed at 1.7 kHz scaled by `crack`, and a low boom from 62 to 30 Hz above size 0.8. A bigger size gives a longer tail, more low end and a louder peak. `synth --ask` now routes punch, kick, smack, melee, impact and thud to it and reads heavy, big, hard, light and small as size; plain "hit" still goes to `modal`. Before, "heavy punch impact" found no recipe and "hit" gave a modal wood tick. Measured at 32 kHz on held-out seed 7: modal wood took 0.04 s to fall 40 dB with a low share (energy under a 200 Hz one-pole) of 0.62; impact size 2.0 takes 0.335 s with a low share of 0.90. Tests in `tests/test_impact.py`, tuned on seeds 1 to 3. Because: harvest of Leonxlnx/merge-conflict (no licence, so only the idea from notes; no code read or copied), whose fighting game layers a falling thump, a knock, a crack and a sub boom. Not heard in a blind listen yet.

## 0.5.0, 2026-12-04

`synth gunshot --param enclosure=0.6 --param distance=0 --out shot.wav`: a new recipe. A noise crack through a band-pass swept from 2.4 to 0.7 kHz (0.6 ms rise), a sine body falling from 320 to 58 Hz, the action click 8 ms in, and a reflected tail whose length (0.45 s plus 1.55 s times enclosure), density and darkness follow `enclosure`; open air (below 0.5) gets a late far-wall slap at 90 ms instead. `distance` takes the crack away first, so a far shot peaks late on its body and tail. `synth --ask` now routes gun, rifle, pistol, shot and gunfire to it and reads room, corridor, alley, street, outdoors and distant from the words; before, "rifle shot in an alley" found no recipe and "gun blast" gave a 2.9 s explosion. Measured at 32 kHz, held-out seed 7: time to fall 40 dB 0.295 s open, 0.99 s at 0.5, 1.83 s in a room; near shot peaks at 2.47 ms, distance 0.7 at 12.81 ms. Tests in `tests/test_gunshot.py`. Because: idea from Leonxlnx/claude-of-duty (MIT), whose browser shooter layers a resonant noise crack, a body sweep and a mechanical transient over a reflection tail that tracks how enclosed the shooter is; written fresh in our style. Not heard in a blind listen yet.

## 0.4.0, 2026-12-04

`synth fire --param broadband=0.3 --param sizes=powerlaw`, now the default: each crackle is 30 % raw noise beside its band-passed part, so it hits every band at once, and crackle sizes follow a truncated power law (energy exponent 1.6 over 20 dB, amplitude E^0.4) instead of uniform(0.2, 1)^2. `--param cluster=0.45` turns on Hawkes clustering (each crackle sets off Poisson(0.45) children about 70 ms later); it is off by default. `broadband=0 sizes=uniform` renders the 0.3.0 sound byte for byte. Bad values stop with a message. Before: band-passed crackles only, so the low and high bands moved apart and the fire could read as water. Tests in `tests/test_fire.py`, tuned on seeds 1 to 3 only. The harvest's detector (log RMS envelopes 800 to 2500 Hz against 6 to 12 kHz, 10 ms) read 0.48, 0.46, 0.42 before and 0.55, 0.52, 0.60 after; held-out seed 7 read 0.47 before and 0.61 after. Clustering did not show in that detector (Fano under 1), so it stays off. Because: harvest of procedural-fire (Leon Lin, MIT, https://github.com/Leonxlnx/procedural-fire), whose fire notes call for broadband, co-modulated crackles. Written fresh from notes; no code copied. Nothing heard yet.

## 0.3.0, 2026-12-04

`synth sea --hs 2 --tp 7.3 --wind 10 --foam 0.1 --seconds 30 --out sea.wav`: a new recipe driven by a sea state. A brown-noise wash, low-passed at 260 Hz plus up to 900 Hz with the wind, is gated by a swell envelope at the peak period `tp` with a slowly warped phase and a slower group gain. Whitecap hiss is white noise high-passed at 900 Hz and low-passed at 1800 Hz plus up to 2600 Hz with the wind, its level rising with the square root of `foam`. A faint pink band near 320 to 1020 Hz carries the wind. `synth` gains `--hs --tp --wind --foam --seconds` flags, and `synth --ask` routes sea, ocean, surf, waves, shore and beach to it. Before: no sea or surf recipe. Tests in `tests/test_sea.py`, tuned on Tp 7.3, U10 10, foam 0.1 only (envelope period 7.2 s). Held-out Tp 12, U10 20, foam 0.3: envelope period 11.75 s, 20-200 Hz 18.3 dB over 4-11 kHz, foam 0 to 0.3 raises 1-4 kHz by 16.2 dB. The first held-out run missed the spectrum gap (14.1 dB) with three hiss poles; four poles fixed it. Because: harvest of open-water (Leon Lin, MIT, https://github.com/Leonxlnx/open-water), whose WebAudio sea is a swell-gated wash with a whitecap hiss. Written fresh from notes; no code or recordings copied. Nothing heard yet.

Bad sea states (seconds or tp not above 0, negative hs or wind, foam outside 0..1) now stop with a message instead of rendering silently (found by the independent check).

## 0.2.6, 2026-12-03

`synth --ask "<words>"`: a small word table in `sfx_synth.py` (`ASK_RULES`) maps plain words to one of our recipes and its params, and prints `{ok, recipe, params, matched}`. With `--out` it renders as `synth` would. When no rule fits, or the words ask for something no recipe can do (break, shatter, smash), it prints `ok: false` with a `nearest` hint and exits 2, so the agent moves to `gen`. Before: the agent picked recipe and params by hand, and "glass breaking" quietly became a struck glass tone. Tests in `tests/test_synth_ask.py`. Held-out, run last: "rain on a tin roof" gives rain surface=hard. Because: harvest of earshot (Leon Lin, MIT, https://github.com/Leonxlnx/earshot), whose front door routes plain words to a sound family. Idea only: the table is written fresh from our own recipes; no earshot code, catalogue or vocabulary copied.

## 0.2.5, 2026-12-02

rights.md gains a row for VSCO 2 Community Edition and VCSL (Versilian Studios): both CC0 1.0, read from their LICENSE files on GitHub, instrument samples not effects. RESEARCH.md turns the 2026-11-28 unverified lead into a verified entry and adds a note on mixer snapshots (one saved mix per game state, from Oxygen Not Included's FMOD banks). No code change. Because: harvest leftovers (lo-sfx-cc0; oni-adaptive-audio owed note).

## 0.2.4, 2026-11-28

`compare REF TEST [--floor 50] [--seconds 30]`: how far a re-encoded or re-synthesized sound is from its reference, blind to phase. Both files go to mono at the lower rate and the shorter length. It prints `band_db` (mean absolute third-octave level difference over 10 ms frames, cells more than 50 dB under the reference's loudest cell left out), `env_r` (correlation of the 5 ms RMS level in dB), `lts_db` (long-term spectrum difference at a twelfth of an octave, 40 dB floor) and `level_db` (test minus reference). Flags are hints to listen: FAR over 4 dB, ENV_DRIFT under 0.95. Before: no command; `check --tone-match` read three bands over a whole file and `set` used waveform correlation. Tests in `Compare` on our own recipes: a file against itself reads 0 dB and r 1; another seed of the gravel step reads 3.65 dB and r 0.989 with no waveform correlation, the reversed file over twice that; half gain reads -6.02 dB level; a one-pole dulled copy raises `lts_db`. Held-out, run once after the command was finished, an error chord at 24 kHz: Opus 16 kbit/s 2.23 dB, a parametric sketch render 3.63 dB, Opus 6 kbit/s 6.79 dB, the order and size the harvest's own numpy metric gave (2.24, 3.59, 6.71). routes.md gains a row for web games that may ship no audio files, rights.md a line that a packed or re-synthesized sound keeps its source's licence, RESEARCH.md the sketch codec numbers and an unverified lead on two CC0 sample sets. Because: harvest: the measuring half of the sketch tool in kevintngo/lumenwake (MIT), which reports these four readings for each sound it packs. Written fresh from notes, no code copied. Uncalibrated against ears; nothing heard.

## 0.2.3, 2026-11-21

`add` takes a per-play playback contract: `--pitch-range`, `--volume-range-db`, `--no-repeat` (stored under `randomize`), `--dist`, `--max-voices`, `--interval`, `--attack`, `--release`, `--mute-paused` (stored under `playback`). `doc --kind impl` prints Distance, Max voices, Interval s, Attack s, Release s and Mute paused columns and the real pitch and volume ranges. `validate` returns `warnings` (never errors): NO_REPEAT_RULE (more than one variation, no no-repeat), NO_DISTANCE (3D, no distance), NO_VOICE_CAP (loop or ambience, no cap), RANGE_ORDER (low above high or unreadable). Optional keys, so no schema bump. Before: the same 3D four-take sound validated with no warnings. Tests in `PlaybackContract`. Because: harvest: RimWorld local harvest 2026-11-21 (technique observed in RimWorld's shipped defs, read as plain data; no files, text or tables copied; written fresh). Defaults unheard.

## 0.2.2, 2026-11-20

`scene --plan scene.json --out scene.wav [--report r.json] [--sr 48000] [--width 0.7]`: renders a stereo scene from a plan of mono sources with keys `[t, az, el, dist]`, `gain_db`, `send_db`, `active` and `loop`, in a room `dry`, `moderate`, `reverberant` (RT60 0.22, 0.5, 1.0 s) or `outdoor`. Keys interpolate in 10 ms steps ramped per sample; equal-power pan from -sin(az)cos(el); 1/d gain past 1 m; a one-pole air low-pass from 20 kHz at 1 m to 6 kHz at 50 m; a send that does not fall with distance into an 8-line feedback delay network (stdlib Python cannot convolve a second-long IR at speed). The return is one mono tail M plus a side S (M through three all-passes, high-passed twice at 1 kHz), L = M + S, R = M - S, so both channels carry the same energy per band. The report lists L/R dB and level per 0.5 s for the mix and per source. Tests in `Scene` on our own tones at 16 kHz: a 440 Hz fly-by from az +90 to -90 and 1 to 4 m reads +32.0, +17.0, +8.7, +2.8, -2.4, -8.3, -16.5, -31.0 dB outdoors and still falls steadily in the moderate room (+13.5 to -4.6); a centred 440 Hz tone sits within 0.4 dB of centre in all three rooms; 4 m reads 12.04 dB under 1 m; a noise tail's L and R are within 1 dB and correlate under 0.95. Because: idea from AMBIT (arXiv:2610.34415), which plans spatial scenes as structured data before rendering; its room classes give the RT60 bands. The model was not used (Linux and CUDA, FOA output); written fresh from our notes, no code from the paper's MIT repository. The harvest prototype's separate noise tails per channel pulled a centred tone 6.5 dB sideways, hence the matched return. Nothing heard yet.

## 0.2.1, 2026-11-20

`avsync --video cut.mp4 [--audio mix.wav] [--fps 25] [--tol 1] [--max-lag 0.5]`: scores a soundtrack against its picture. Video events are rises in the mean change of 64x36 gray frames (ffmpeg), above median + 3 MAD and 10% of the largest rise, 4 frames apart; audio onsets come from the existing onset reader. It reports `lag_ms` (median nearest audio-minus-video offset, positive = late), matches within `--tol` frames at 0 and after the lag, and flags LATE, EARLY, LOW_MATCH (under half the motion events have a sound), FEW_EVENTS (under 3 pairs, lag not trusted) and NO_EVENTS. Tests in `AvSync` build a flash-and-click clip with ffmpeg: 120 ms late reads 109 ms, 5/5 matched after the lag and 0/5 at 0; the in-sync mix reads -11 ms. Because: idea from LiveFoley (arXiv:2611.05988), which measures sync against the picture per event and puts noticeable action lag near 0.34 s; paper CC BY-NC-ND and no code released, so written fresh from notes. Uncalibrated on generated foley.

## 0.2.0, 2026-11-19

Books round 6. `check` reads the delay between stereo channels and flags HAAS_ECHO above 30 ms; `check --noise` flags NOISE_PERIOD when a noise buffer repeats; `set --force` flags FORCE_GAIN_ONLY when the louder takes are not brighter. `edit --op softclip`. `edit --op convolve` pads the input by the impulse length: afir stopped at the input's end and cut the tail (the level test now compares energy, since the wet file is longer). `synth granular` and `colour=white|pink|brown` on `wind` and `rain`. plan.md: force and distance (louder is brighter, dry-to-reverb ratio, reverb on a shared return); edit.md: one modulation fuses layers; finish.md: Unity import by use. Tests in `BooksRound6`, each check proved on a bad and a good case. Because: Boulanger ed., *The Csound Book* (ch. 6, 7, 11, 16, 18, 23, 25, 29-30); Wilson, *Make: Analog Synthesizers* (ch. 3, 7); Lanham, *Game Audio Development with Unity 5.X* (ch. 11). Thresholds uncalibrated; nothing heard.

## 0.1.29, 2026-11-18

Fix: `edit --op convolve` came out about 43 dB too quiet with a `synth ir` impulse (dry pluck RMS -24 dB, wet at `--value 1` RMS -65 dB). Cause: ffmpeg afir's default `irnorm=1` rescales the IR. The IR now goes in raw (`irnorm=-1`, `gtype=none`) and the wet path is scaled to the dry RMS before the `--value` mix; new `--wet-db` (default 0) sets the wet level against the dry. A mix that would clip is pulled to -1 dBFS. After: wet RMS -24 dB at `--value 1`. Test `test_convolve_wet_level_matches_dry`. Because: bug report from a musicwright session (its `mw.py reverb` had the level right).

## 0.1.28, 2026-11-18

`synth ir`: a reverb impulse made from seeded noise under a power-law decay, through a one-pole low-pass whose cutoff falls from `bright` to `dark` over the tail, for `edit --op convolve` with no licence question. `edit --op compress` (`--value` threshold dB, default -6; `--ratio`, default 6): a peak-follower bus compressor with no make-up gain. finish.md: in WebAudio, set an AudioParam only on a change over 1%. Tests in `ReverbAndCompress`. Because: ideas from vitaminclaude/voidstruck (PolyForm Strict; ideas only, written fresh, no code copied); unverified by listening.

## 0.1.27, 2026-11-18

edit.md: pitched SFX and chimes take their notes from a pentatonic of the music's current key, cross-linked to musicwright-game. Because: idea from robinduckett/boo-mas (no licence; our own words, no code copied).

## 0.1.26, 2026-11-14

`synth pluck` (Karplus-Strong: hz, t60) and `whoosh --param passby=0.05-0.5`, which bends pitch fastest and peaks loudness at the closest point like a passing source; default whoosh is unchanged. thresholds.md: tuned hits need about 30 ms of body. Tests in `PluckAndPassby` (pitch within 1% at 110-440 Hz by FFT peak). An FM bell was built and failed `check` (CLICK, END_SILENCE), so it is not shipped. Because: Loy, *Musimathics* vols. 1-2 (sec. 6.10, 7.12, 9.4.8, 9.7.1); hit length a book rule, unverified; none heard.


edit.md: Rubber Band (R3, --formant, --pitchmap/--timemap) for pitch shifts that keep length or follow a path. Because: musicwright slide guitar study, 2026-11-13; unverified by listening.

## 0.1.25, 2026-11-13

`sequence --walkers N` overlays N walkers with their own phase and pace for a group footstep bed; default 1 is unchanged. plan.md Footsteps: three or more walkers get one group bed matched to surface, pace and room instead of per-step sync. edit.md: build a natural bed from many copies of one short unit with `sequence`. Test in `GroupBed`. Because: Murch, *Suddenly Something Clicked* (2025, ch. 21); book rules, unverified by listening.

## 0.1.24, 2026-11-13

`check --mono` reads the loss when channels are summed and flags MONO_LOSS above 3 dB; it runs by itself for `spatial: 3D` list sounds, which also get STEREO_3D when the file is stereo. `layer` warns ONSETS_COINCIDE when two layers' first onsets fall within 3 ms (skipped for the `offset` bed recipe). plan.md gains the job-first gate, 3D sounds ship mono, a repeated-trigger test before handover and 6 to 8 footstep takes per surface; edit.md gains layer staging and a note on tail spread in a set. Tests in `MonoFold` and `LayerOnsets`. Because: Zdanowicz and Bambrick, *The Game Audio Strategy Guide* (ch. 3, 8); measurements in thresholds.md.

## 0.1.23, 2026-11-07

From Bilbao, *Numerical Sound Synthesis* (sec. 1.2.2, 7.5.1): `synth modal` takes `strike` (0-1, where the object is hit; mode i is weighted by |sin(i pi strike)|, so a hit at the middle loses every second mode) and `velocity` (0-1, a harder hit is a shorter contact and a brighter sound). Left out, the sound is unchanged. Tests in `ModalStrike`. `routes.md` names both and says what the modal recipe cannot do (large-amplitude plates: cymbal crash, gong swell).

## 0.1.22, 2026-11-07

Reference only, from Francis, *The Audio Effects Workshop* (ch. 3, 13, 14): `edit.md` gains level before effects (envelope over compressor for a rogue peak), effect order in a chain, and serial against parallel chains.

## 0.1.21, 2026-11-07

Reference only, from Zizza, *Game Audio Fundamentals* (ch. 8, 11): `plan.md` From a game gains pickups and UI tuned to the score key, overlap limits for rapid pickups, priority as the cut order for low-end ports, and estimated against actual time per asset.

## 0.1.20, 2026-11-07

Reference only, from Lanham, *Game Audio Development With Unity 5.x* (ch. 3, 11): `finish.md` Unity line gains mixer DSP economy (Max Distance below the 500 default, one shared reverb or duck on a return, a duck with a soft knee and a longer release than the book's 10 ms).

## 0.1.19, 2026-11-07

Reference only, from Yewdall, *Practical Art of Motion Picture Sound*, 4th ed. (p. 351, 489, 502-506): `finish.md` gains Foreign M&E (no holes; production effects and foley laid back in when dialogue is muted), `edit.md` gains Show kit (approved premixed recurring events, baked whip pans), `plan.md` Ambience keeps single placeable elements apart from their bed.

## 0.1.18, 2026-11-07

Reference only, from Holman, *Sound for Film and Television* (3rd ed., p. 76, 161-166): `plan.md` Ambience gains scene grammar (ambience across a cut, masking split, prelap and postlap), `edit.md` gains Futz and worldize, `finish.md` gains film delivery (44.1 to 48 kHz resampling, DM&E stems for foreign versions).

## 0.1.17, 2026-11-07

Reference only, from Pirkle, *Designing Audio Effect Plugins in C++* (2nd ed., sec. 15.1-15.2, 17.1-17.4, 18.2-18.7, 19.1, ch. 2): `edit.md` gains From plugin DSP (echo and resonance rules for a hand-built reverb, gating to a floor, look-ahead before a limiter, oversampling before drive, smoothing swept parameters, modulated delay starting values).

## 0.1.16, 2026-11-07

Reference only, from Russ, *Sound Synthesis and Sampling* (2nd ed., sec. 4.3, 6.2-6.3, 6.8.3): `edit.md` gains From synthesis and sampling (render every variant from the original, why voices and fixed-spectrum hits take small pitch moves, a short alien onset layer on the hardest hits, a fuse check for layer levels).

## 0.1.15, 2026-11-07

Reference only, from Viers, *The Sound Effects Bible* (2008, ch. 18): `edit.md` gains Builds by event (explosion parts and trail-off, crash level contrast, automatic fire from single shots at the real rate, body falls, punches, swords, rumble, mouse-over, laser, clean attack spliced onto a fuller take) and a creature performance tip.

## 0.1.14, 2026-11-07

Reference only, from Ament, *The Foley Grail* (3rd ed., ch. 5, 10 and 11): `plan.md` gains late-over-early sync tolerance (one frame late passes, one early does not), shift a whole run before moving single hits, a sync sweet spot for busy props, thinner foley under songs, foley style matched to the picture, signature sounds, and mixed footfall kinds in a walk.

## 0.1.13, 2026-11-07

Reference only, from Collins, *Game Sound* (MIT, 2008, ch. 5 and 7): `plan.md` From a game gains what each event tells the player (warnings stay audible, a visual twin when the game must play muted), fixed, adaptive or interactive events, a dry source with the room added in the engine, object and material names, and more variants for long games.

## 0.1.12, 2026-11-07

`synth` gains bubbles, rain, motor and cricket, from Farnell, *Designing Sound* ch. 35, 38, 44 and 50 (written fresh from notes, no patches ported). Each passes `check` at its defaults; none has been in a blind listen yet.

## 0.1.11, 2026-11-07

Reference only, from Chion, *Audio-Vision* (2019 ed.): `plan.md` From a film cut gains sync binding, material detail, the room's response to loud events, and a silent, blind, together check. Untested on generated audio.

## 0.1.10, 2026-11-07

Reference only: `thresholds.md` records TONE_MISMATCH on real room tone. The 6 dB limit stays, and one-shot flags that real tone always trips are named. No code behaviour changes.

## 0.1.9, 2026-11-07

Reference only, from Cowan, *The Effects of Sound on People* (2016): `edit.md` gains Unpleasant or wearing. Untested on generated audio.

## 0.1.8, 2026-11-07

`synth list` prints every recipe, its parameters and materials. Because: the first worth A/B runs read `sfx.py` source to find them and one hit its turn cap. Evals are now graded on results by `evals/check_sfx.py`, not on calling `sfx.py`; routes stay as a separate check in `run_local.py`.

## 0.1.7, 2026-11-07

Reference only. `plan.md` gains Name the excitation and `edit.md` Stretching without resampling, from Miranda, *Computer Sound Design*, plus a line from Reveillac. `thresholds.md` records the attack skip test: no change to CLICK. Steiglitz read and nothing taken.

## 0.1.6, 2026-11-07

Reference only, from Fry, *Sound Design for the Stage* (2019): `plan.md` gains Question each sound, `edit.md` Moves from theatre, `rights.md` Recording your own. Theatre practice, untested on generated audio. Fry's advice to cut bass for distance is marked as taste, since air absorbs mainly highs.

## 0.1.5, 2026-11-07

Fish and layer listen applied to `references/edit.md`: winners spread over first take, another seed, parts and `bigger`, near chance, so layering is an option and not a proven upgrade. Fix: `gen` no longer crashes with a traceback when a busy host misses one poll, and reports a refused prompt as an error.

## 0.1.4, 2026-11-07

Reference only: `references/edit.md` gains shaping moves from Aikin, *Power Tools for Synthesizer Programming* (2004): noise for wind, sync, ring mod, detune in hertz, distortion by layer, reverb and delay. A music book, untested on generated sound.

## 0.1.3, 2026-11-07

Boundary and pilot listens applied: single hits and a comic sting stay on SA3 Medium, a melody goes to musicwright, and layering stayed in the film advice. New `add --gain` for `place`, `layer --recipe bigger|pitch|offset`, `record-sheet`, and a SEAM_SPECTRAL check on loops. A predictor click detector and shorter noise-floor frames were tested and rejected; see thresholds.md.

Reference: `references/edit.md` gains Building from parts, from Shepard, *Refining Sound* (2013), and found-sound moves from Murphy, *Ears to the Ground* (2024). Both untested on generated sound.

## 0.1.2, 2026-11-06

New `tone`, `check --tone-match` and `pop`, from the book notes. Fixes found by the Mentos pilot: `place` anchors a bed at its start instead of its loudest moment, which reported a misleading negative start; `gen` waits 30 s, not 6, for a busy host, which had dropped a whole render as unreachable.

## 0.1.1, 2026-11-06

Routes set from a blind listen: SA3 Medium 10 of 12, procedural 2, Small SFX 0. `gen` now prefers Medium over Small SFX, and the idle host still comes first.

## 0.1.0, 2026-11-06

Reference: `references/edit.md` gains reason-based moves for thin or muddy output from Case, *Sound FX* (2007). Because: a book run for the ai-sfx beat; nothing there said why a move works. All marked unheard.

First release: `sfx.py` (plan, synth, gen, checks, edits, finish, documents, ship), `sounds.json` schema 1, references. Routes unheard until the bake-off page is answered.
