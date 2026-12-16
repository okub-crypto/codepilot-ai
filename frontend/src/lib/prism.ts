/**
 * Registers only the languages we highlight.
 *
 * `Prism` (the default export of react-syntax-highlighter) bundles every Prism
 * language — roughly 200 of them. `PrismLight` plus explicit registration keeps
 * the chat chunk small.
 */
import { PrismLight } from "react-syntax-highlighter";

import bash from "react-syntax-highlighter/dist/esm/languages/prism/bash";
import c from "react-syntax-highlighter/dist/esm/languages/prism/c";
import cpp from "react-syntax-highlighter/dist/esm/languages/prism/cpp";
import csharp from "react-syntax-highlighter/dist/esm/languages/prism/csharp";
import css from "react-syntax-highlighter/dist/esm/languages/prism/css";
import diff from "react-syntax-highlighter/dist/esm/languages/prism/diff";
import docker from "react-syntax-highlighter/dist/esm/languages/prism/docker";
import go from "react-syntax-highlighter/dist/esm/languages/prism/go";
import graphql from "react-syntax-highlighter/dist/esm/languages/prism/graphql";
import java from "react-syntax-highlighter/dist/esm/languages/prism/java";
import javascript from "react-syntax-highlighter/dist/esm/languages/prism/javascript";
import json from "react-syntax-highlighter/dist/esm/languages/prism/json";
import jsx from "react-syntax-highlighter/dist/esm/languages/prism/jsx";
import kotlin from "react-syntax-highlighter/dist/esm/languages/prism/kotlin";
import markdown from "react-syntax-highlighter/dist/esm/languages/prism/markdown";
import markup from "react-syntax-highlighter/dist/esm/languages/prism/markup";
import php from "react-syntax-highlighter/dist/esm/languages/prism/php";
import python from "react-syntax-highlighter/dist/esm/languages/prism/python";
import ruby from "react-syntax-highlighter/dist/esm/languages/prism/ruby";
import rust from "react-syntax-highlighter/dist/esm/languages/prism/rust";
import sql from "react-syntax-highlighter/dist/esm/languages/prism/sql";
import swift from "react-syntax-highlighter/dist/esm/languages/prism/swift";
import toml from "react-syntax-highlighter/dist/esm/languages/prism/toml";
import tsx from "react-syntax-highlighter/dist/esm/languages/prism/tsx";
import typescript from "react-syntax-highlighter/dist/esm/languages/prism/typescript";
import yaml from "react-syntax-highlighter/dist/esm/languages/prism/yaml";

const LANGUAGES: Record<string, unknown> = {
  bash, sh: bash, shell: bash, zsh: bash,
  c, cpp, csharp, cs: csharp,
  css, diff, docker, dockerfile: docker,
  go, graphql, gql: graphql,
  java, javascript, js: javascript, json,
  jsx, kotlin, markdown, md: markdown,
  markup, html: markup, xml: markup,
  php, python, py: python,
  ruby, rust, sql, swift, toml,
  tsx, typescript, ts: typescript,
  yaml, yml: yaml,
};

let registered = false;

export function registerLanguages(): void {
  if (registered) return;
  for (const [name, definition] of Object.entries(LANGUAGES)) {
    PrismLight.registerLanguage(name, definition as never);
  }
  registered = true;
}

/** Lower-cases a language hint; Prism resolves registered aliases itself. */
export function normalizeLanguage(language?: string | null): string {
  return (language ?? "").toLowerCase();
}
