import js from "@eslint/js";
import vue from "eslint-plugin-vue";
import globals from "globals";

// Names the game's UI runtime injects, plus DOMPurify, which the mod loads itself from ui/lib.
// No game files needed: ESLint does not resolve "@/..." imports.
const game = Object.fromEntries(["bngApi", "bngVue", "lua", "vueRouter", "angular", "beamng", "StreamsManager", "DOMPurify"].map(n => [n, "readonly"]));

export default [
  { ignores: ["ui/lib/**"] },
  js.configs.recommended,
  ...vue.configs["flat/essential"],
  {
    files: ["ui/**/*.{js,vue}"],
    languageOptions: { ecmaVersion: "latest", sourceType: "module", globals: { ...globals.browser, ...game } },
    rules: {
      "no-unused-vars": "off",          // 52 hits, style only
      "no-useless-escape": "off",       // harmless
      "vue/valid-template-root": "off", // two deliberate empty templates
    },
  },
];
