// Run with node tests/widgets.mjs. Simulate LiteGraph positional restoration.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

let extension;
const source = readFileSync(new URL("../web/monitor.js", import.meta.url), "utf8");
vm.runInNewContext(source.replace(/^import .*$/gm, ""), {
  app: { registerExtension(ext) { extension = ext; } },
});
class Processor {
  constructor() {
    this.widgets = ["periodic_gain_correction", "noise_substitution",
      "noise_substitution_sensitivity", "backend", "seed", "control_after_generate",
      "mode", "restore_attacks"].map(name => ({ name, options: {} }));
    this.onNodeCreated();
  }
  configure({widgets_values}) {
    widgets_values.forEach((value, i) => { this.widgets[i].value = value; });
  }
}
extension.beforeRegisterNodeDef(Processor, {name: "DeFizzle"});
for (const tail of [[], [true], [false]]) {
  const legacy = [0.25, 0.8, 0.35, "cpu", 77, "increment", ...tail];
  for (const mode of [undefined, "noise_substitution", "unrepeat"]) {
    const node = new Processor();
    const values = legacy.slice();
    if (mode) values.splice(1, 0, mode);
    node.configure({widgets_values: Object.freeze(values)});
    assert.equal(node.widgets[1].name, "mode");
    assert.equal(node.widgets[1].value, mode ?? "noise_substitution");
    const label = node.widgets[1].options.getOptionLabel;
    assert.equal(label("noise_substitution"), "Noise substitution");
    assert.equal(label("unrepeat"), "Unrepeat");
    assert.equal(node.widgets[4].name, "restore_attacks");
    assert.equal(node.widgets[4].label, "Restore attacks");
    const expected = [0.25, mode ?? "noise_substitution", 0.8, 0.35,
      tail[0] ?? false, "cpu", 77, "increment"];
    assert.deepEqual(node.widgets.map(w => w.value), expected);
    const reloaded = new Processor();
    reloaded.configure({widgets_values: Object.freeze(expected)});
    assert.deepEqual(reloaded.widgets.map(w => w.value), expected);
  }
}
