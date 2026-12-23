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
      "mode", "restore_attacks"].map(name => ({ name }));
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
    assert.deepEqual(node.widgets.filter(w => w.name !== "mode").map(w => w.value),
      [...legacy.slice(0, 6), tail[0]]);
  }
}
