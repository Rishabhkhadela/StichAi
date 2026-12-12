import next from "eslint-config-next/core-web-vitals";
export default [
  ...next,
  {
    rules: {
      "@next/next/no-img-element": "off",
      "@next/next/no-html-link-for-pages": "off",
    },
  },
  { ignores: [".next/**", "src/contract.ts", "test-results/**"] },
];
