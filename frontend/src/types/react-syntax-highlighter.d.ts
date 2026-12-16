// react-syntax-highlighter ships no types for its deep ESM entry points.
declare module "react-syntax-highlighter/dist/esm/styles/prism" {
  export const oneDark: Record<string, React.CSSProperties>;
  export const oneLight: Record<string, React.CSSProperties>;
  export const vscDarkPlus: Record<string, React.CSSProperties>;
}

declare module "react-syntax-highlighter/dist/esm/languages/prism/*" {
  const language: unknown;
  export default language;
}
