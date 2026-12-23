// Run with node tests/widgets.mjs. Simulate LiteGraph positional restoration.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

let extension;
const source = readFileSync(new URL("../web/monitor.js", import.meta.url), "utf8");
vm.runInNewContext(source.replace(/^import .*$/gm, ""), {
  app: { registerExtension(ext) { extension = ext; } },
});
const gain = "periodic_gain_correction";
class Processor {
  constructor() {
    this.widgets = [];
    for (const name of [gain, "noise_substitution", "noise_substitution_sensitivity",
      "backend", "seed", "control_after_generate", "mode", "restore_attacks"]) {
      this.addWidget("number", name, 0);
    }
    this.onNodeCreated();
  }
  addWidget(type, name, value) {
    const widget = {type, name, value, options: {}};
    this.widgets.push(widget);
    return widget;
  }
  configure({widgets_values, widgets_values_named}) {
    this.widgets.forEach((w, i) => { w.value = widgets_values_named?.[w.name] ?? widgets_values[i]; });
  }
  serialize() {
    const info = {
      widgets_values: this.widgets.map(w => w.value),
      widgets_values_named: Object.fromEntries(this.widgets.map(w => [w.name, w.value])),
    };
    this.onSerialize(info);
    return info;
  }
}
extension.beforeRegisterNodeDef(Processor, {name: "DeFizzle"});
const fresh = new Processor();
const [mode, , , restore, correction] = fresh.widgets;
assert.equal(mode.name, "mode");
assert.equal(mode.options.getOptionLabel("noise_substitution"), "Noise substitution");
assert.equal(mode.options.getOptionLabel("unrepeat"), "Unrepeat");
assert.equal(restore.label, "Restore attacks");
assert.equal(correction.type, "toggle");
assert.equal(correction.value, false);
assert.equal(correction.serializeValue(), 0);
correction.value = true;
assert.equal(correction.serializeValue(), 1);

const template = JSON.parse(readFileSync(
  new URL("../example_workflows/DeFizzle - Basic Audio.json", import.meta.url), "utf8"
)).nodes.find(n => n.type === "DeFizzle");
for (const named of [undefined, template.widgets_values_named]) {
  const node = new Processor();
  node.configure({...template, widgets_values_named: named});
  assert.deepEqual(node.serialize().widgets_values,
    ["noise_substitution", 1, 0.5, true, 0, "gpu", 42, "fixed"]);
}

for (const mix of [0, 0.25, 1]) {
  for (const tail of [[], [true], [false]]) {
    for (const mode of [undefined, "noise_substitution", "unrepeat"]) {
      const expected = [mode ?? "noise_substitution", 0.8, 0.35,
        tail[0] ?? false, mix, "cpu", 77, "increment"];
      const old = [mix, 0.8, 0.35, "cpu", 77, "increment", ...tail];
      if (mode) old.splice(1, 0, mode);
      const previous = [mix, ...expected.slice(0, 4), ...expected.slice(5)];
      for (const values of [old, previous, expected]) {
        const node = new Processor();
        node.configure({widgets_values: Object.freeze(values)});
        const widget = node.widgets[4];
        assert.equal(widget.value, Boolean(mix));
        assert.equal(widget.serializeValue(), mix);
        const info = node.serialize();
        assert.deepEqual(info.widgets_values, expected);
        assert.equal(info.widgets_values_named[gain], mix);
        const copy = new Processor();
        copy.configure({...info, widgets_values: []});
        assert.deepEqual(copy.serialize().widgets_values, expected);
      }
    }
  }
}
