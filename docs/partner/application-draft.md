# Chess.com authentication request — draft for owner review

[Chess.com authentication and connected-board form](https://docs.google.com/forms/d/e/1FAIpQLSds2AeKLj9xqgu96Pu-rEAS0ItyqDbZbSgUFer0Mo6qMRx4Jg/viewform) ·
[Architecture summary](one-pager.md) · [Source](https://github.com/babarkkhan/ChessBob)

## Application description

> I built ChessBob, a Raspberry Pi prototype for households that share a touchscreen
> chess device. The 7-inch device boots into a picker with separate player profiles
> and optional player PINs. Players sign in and play directly on the official
> Chess.com website in fullscreen Chromium. A separate offline mode supports local
> two-player chess and an isolated computer opponent.
>
> I would like to discuss whether Chess.com offers an approved sign-in flow for
> this kind of device, such as an authorization flow a player can complete on
> their phone and use to establish the official web session on ChessBob. I would
> also welcome a fair-play review of the online/offline boundary and guidance on
> the terms for a small pilot or commercial product.

**Connected board answer:** No. ChessBob is a touchscreen that displays the web
board. Moves are made directly in the Chess.com interface.

**Project link:** Link the verified GitHub revision and, if available, a short demo.
Use the owner's contact email and Chess.com username in the required fields.

## Before submitting

- [ ] Privately verify touch-only sign-in and sign-in persistence after a reboot
  with two eligible test accounts. Complete any two-factor prompt privately.
- [ ] Record a short demo showing boot, profile selection, the official site,
  offline play, and the return to the picker. Keep account details out of the demo.
- [ ] Verify the linked CI run and confirm the demo matches the linked revision.
- [ ] Use [Chess.com's child safety guidance](https://support.chess.com/en/articles/16208488-how-does-chess-com-help-keep-children-safe)
  and [user agreement](https://www.chess.com/legal/user-agreement) to frame the
  questions about account eligibility and a potential pilot.
