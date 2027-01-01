#!/bin/sh
# For desks/try-inside.sh: an extension that asks this GNOME for every name that Athena's extension uses, also those that a short trial never reaches.
# It writes what isn't there into ~/missing-names; an empty file is good.
set -eu
cd "$(dirname "$0")/../shell-ext"
to="$HOME/.local/share/gnome-shell/extensions/names@try"; mkdir -p "$to"
sed 's/"uuid":"[^"]*"/"uuid":"names@try"/; s/"settings-schema":"[^"]*",//' metadata.json > "$to/metadata.json"
names=$(sed 's,//.*,,' extension.js start.js card.js undo.js board.js away.js keys.js | grep -oE "\b(Main|Photo|Clutter|Cogl|Meta|Shell|St|Pango|PangoCairo|Graphene|GdkPixbuf)(\.[A-Za-z_][A-Za-z0-9_]*)+" | sort -u | sed "s/.*/'&',/" | tr -d '\n')
cat > "$to/extension.js" <<J
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
const from = {Main: 'resource:///org/gnome/shell/ui/main.js', Photo: 'resource:///org/gnome/shell/ui/screenshot.js'};
export default class Names extends Extension {
  async enable() {
    const gone = [], has = {};
    for (const name of [$names]) {
      const [first, ...rest] = name.split('.');
      try { has[first] ??= from[first] ? await import(from[first]) : (await import('gi://' + first)).default; } catch (e) { gone.push(first + ': ' + e.message); continue; }
      let at = has[first];
      for (const part of rest) { if (at === null) break; if (at[part] === undefined) { gone.push(name); break; } at = at[part]; }
    }
    GLib.file_set_contents(GLib.get_home_dir() + '/missing-names', [...new Set(gone)].join('\n'));
  }
  disable() {}
}
J
