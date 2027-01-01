Copy of https://github.com/ElHanko/mixxx-ddj-flx4-mapping (MIT, see LICENSE),
commit 231e902216498d69c9de59ed69f7e8196cd02dd1. `controllers/` are flattened into this folder,
`effects/chains/` is in `chains/`.

Changed here since:

- LOOP OUT redraws the loop lights, which otherwise stopped blinking when pressed in a running loop.
- Letting go of a momentary stem pad (Extended) unmutes even if SHIFT changed its channel.
- Starting up touches and lets go of each platter once in Mixxx, which sets a value Mixxx's brake and
  spinback otherwise read uninitialised (seen in 2.6.1: instant brake, runaway spinback).
