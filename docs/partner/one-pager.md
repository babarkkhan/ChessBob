# ChessBob prototype

ChessBob is a tabletop touchscreen for a household that shares a chess device. The
prototype runs on a Raspberry Pi 5 and a 7-inch, 1024×600 display. It boots into a
player picker with up to four profiles, separate browser sessions, and optional
player PINs managed by a parent.

## Online and offline play

In online mode, ChessBob opens the official Chess.com website fullscreen. The
website handles sign-in, game display, and moves. Players interact with the site
directly. Chromium keeps each player's session in a separate local browser profile,
and password saving and DevTools are disabled by managed policy.

In offline mode, the player can play on the same screen with another person or
against a JavaScript opponent. The picker waits for the online browser to close
before opening the offline browser. The offline browser and board server run in a
loopback-only network namespace with a disposable browser profile. Exit closes both
and returns to the picker.

The Pi tests covered profile PINs, browser switching and crash recovery, a fullscreen
offline game, and return to the picker. The launcher uses process and window state
to manage the browsers. CI checks the source for prohibited engine binaries, UCI
clients, browser automation tooling, and debugging flags.

## What we would like to discuss

1. An approved sign-in flow for a dedicated touchscreen running the official web UI.
2. Fair-play review of the separation between the online browser and the offline engine.
3. The terms for a small family pilot and a potential commercial device, including
   account eligibility, guardian consent, social controls, and branding.

The prototype uses existing Chess.com accounts. ChessKid is a possible future
destination. ChessBob is an independent project. [Source and build notes](https://github.com/babarkkhan/ChessBob).
