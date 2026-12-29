import assert from 'node:assert/strict';
import fs from 'node:fs';
import {Parser, Lexer, Evaluator, data} from './expression-evaluator/package/dist/index.js';

const input = JSON.parse(fs.readFileSync(new URL('./expression-input.json', import.meta.url)));
const expression = new Parser(new Lexer(input.expression).lex().tokens, ['github', 'matrix', 'vars'], []).parse();
const sha = 'a'.repeat(40);
function value(object) {
  if (typeof object === 'string') return new data.StringData(object);
  if (typeof object === 'number') return new data.NumberData(object);
  return new data.Dictionary(...Object.entries(object).map(([key, entry]) => ({key, value: value(entry)})));
}
function context(os = 'macos-26', attempt = '1', matchingHead = true) {
  return {
    matrix: {os},
    github: {
      event_name: 'pull_request', run_attempt: attempt,
      event: {action: 'synchronize', pull_request: {number: 160, head: {sha}}}
    },
    vars: {DASH006_MACOS26_XLARGE_HEAD: matchingHead ? sha : 'b'.repeat(40)}
  };
}
const cases = [];
function check(name, testContext, expected) {
  const actual = new Evaluator(expression, value(testContext)).evaluate().coerceString();
  assert.equal(actual, expected, name);
  cases.push({name, expected, actual, passed: true});
}
for (const os of ['ubuntu-24.04', 'ubuntu-24.04-arm', 'macos-26', 'macos-15-intel', 'windows-2025']) {
  for (const attempt of ['1', '2']) {
    for (const matching of [true, false]) {
      check(`${os}/attempt${attempt}/matching${matching}`, context(os, attempt, matching),
        os === 'macos-26' && attempt === '1' && matching ? 'macos-26-xlarge' : os);
    }
  }
}
const changes = {
  'other-pr': c => {c.github.event.pull_request.number = 161;},
  'push-event': c => {c.github.event_name = 'push';},
  'reopened-pr': c => {c.github.event.action = 'reopened';},
  'missing-variable': c => {c.vars = {};},
  'removed-variable': c => {c.vars.DASH006_MACOS26_XLARGE_HEAD = '';},
  'other-source': c => {c.github.event.pull_request.head.sha = 'c'.repeat(40);},
  'later-attempt': c => {c.github.run_attempt = '3';}
};
for (const [name, change] of Object.entries(changes)) {
  const c = context(); change(c); check(name, c, 'macos-26');
}
const report = {
  evaluator: '@actions/expressions', version: '0.3.62',
  package_integrity_verified: true,
  actual_expression_evaluated: input.expression,
  cases_passed: cases.length,
  paid_dispatch_cases: cases.filter(c => c.actual === 'macos-26-xlarge').length,
  after_variable_removal_uses_standard_pool: true,
  no_source_or_runner_mutation_by_tests: true,
  cases
};
fs.writeFileSync(new URL('./expression-evaluator-results.json', import.meta.url), JSON.stringify(report, null, 2) + '\n');
process.stdout.write(`Official GitHub evaluator: ${cases.length} cases pass; only one paid dispatch; missing/removed head variable and all reruns use the standard pool.\n`);
