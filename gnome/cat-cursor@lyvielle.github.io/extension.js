// Answers one question over D-Bus for Cat Cursor: where is the pointer? (x, y, buttons and modifier mask)
import Gio from 'gi://Gio';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const IFACE = `
<node>
  <interface name="io.github.lyvielle.CatCursor">
    <method name="Pointer">
      <arg type="i" direction="out" name="x"/>
      <arg type="i" direction="out" name="y"/>
      <arg type="u" direction="out" name="mask"/>
    </method>
  </interface>
</node>`;

export default class CatCursorHelper extends Extension {
    enable() {
        this._object = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._object.export(Gio.DBus.session, '/io/github/lyvielle/CatCursor');
        this._name = Gio.bus_own_name_on_connection(Gio.DBus.session, 'io.github.lyvielle.CatCursor',
            Gio.BusNameOwnerFlags.NONE, null, null);
    }

    disable() {
        Gio.bus_unown_name(this._name);
        this._object.unexport();
        this._object = null;
    }

    Pointer() {
        const [x, y, mask] = global.get_pointer();
        return [x, y, mask];
    }
}
