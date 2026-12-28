#!/bin/sh
# Puts the desktop add-on in place and restarts only it.
cd "$(dirname "$0")" && X=~/.local/share/gnome-shell/extensions/grab-throw@local && cp *.js metadata.json "$X/" && cp schemas/* "$X/schemas/" && gnome-extensions disable grab-throw@local && gnome-extensions enable grab-throw@local
