# Contributing

Grazie per l'interesse! Linee guida brevi.

## Struttura
- `packetradio/core/` — backend/logica (config, gen, process, status, hardware, ptt, monitor, rnode, network, positions, mapserver, components, check, detect, events).
- `packetradio/cli.py`, `tui.py`, `gui.py` — interfacce (stesso core).
- `configs/` — script bash e template `*.example`.
- `docs/` — documentazione.

## Convenzioni
- Python 3.9+, solo stdlib nel core; opzionali: `textual` (TUI).
- I file personali dell'utente stanno in `~/.config/packetradio/` (fuori dal repo) e NON vanno committati.
- `packetradio gen` non sovrascrive file esistenti (usa `--overwrite` con backup).
- Niente reimplementazione di demodulatori/decoder esterni (DireWolf, WSJT-X, …): si orchestrano.

## Test
```bash
python3 -m unittest discover -s tests -v
```
