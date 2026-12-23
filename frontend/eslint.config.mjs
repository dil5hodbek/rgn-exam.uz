import coreWebVitals from "eslint-config-next/core-web-vitals";

const config = [
  { ignores: [".next*/**", "node_modules/**", "next-env.d.ts"] },
  ...coreWebVitals,
  {
    // New in eslint-plugin-react-hooks 7, aimed at the React Compiler, which
    // this app doesn't use. Reported, but existing code doesn't fail on them.
    rules: {
      "react-hooks/immutability": "warn",
      "react-hooks/purity": "warn",
      "react-hooks/refs": "warn",
      "react-hooks/set-state-in-effect": "warn",
    },
  },
];
export default config;
