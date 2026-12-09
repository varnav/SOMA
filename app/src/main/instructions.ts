import fs from 'node:fs';
import { INSTRUCTIONS_MAX } from '../shared/settings';
import { instructionsFile } from './paths';
import { writeAtomic } from './skills';

/**
 * The user's personal instructions for the agent: "from now on the bed temperature is 5 degrees higher". A text file in
 * the app data, like the global CLAUDE.md of Claude Code. They belong to the user, not to a model: no copy goes into the
 * model folder, its ZIP or its Git history. Every agent learns them its own way: SOMA AI in its system prompt, agents in
 * a terminal from `soma build` and `soma instructions` (SOMA_INSTRUCTIONS in terminalEnv, the rule in AGENTS.md).
 */
export function readInstructions(): string {
  try { return fs.readFileSync(instructionsFile(), 'utf8').replace(/^﻿/, '').replace(/\r\n/g, '\n'); } catch { return ''; }
}

export function writeInstructions(text: unknown): { ok: boolean; error?: string; text: string } {
  if (typeof text !== 'string') return { ok: false, error: 'The instructions must be text.', text: readInstructions() };
  if (text.length > INSTRUCTIONS_MAX) return { ok: false, error: `Too long: at most ${INSTRUCTIONS_MAX} characters. A long text costs the agent attention in every conversation.`, text: readInstructions() };
  if (text.includes('\0')) return { ok: false, error: 'The instructions contain a character that is not text.', text: readInstructions() };
  const clean = text.replace(/\r\n/g, '\n');
  try {
    // Empty: the file goes away instead of staying empty
    if (!clean.trim()) fs.rmSync(instructionsFile(), { force: true });
    else writeAtomic(instructionsFile(), clean.endsWith('\n') ? clean : `${clean}\n`);
  } catch (e) { return { ok: false, error: `Could not save the instructions: ${e instanceof Error ? e.message : String(e)}`, text: readInstructions() }; }
  return { ok: true, text: readInstructions() };
}

/** For pi's system prompt, null when there are none. */
export function instructionsPrompt(): string | null {
  const t = readInstructions().trim();
  return t
    ? `Personal instructions of the user (SOMA Settings > General). They apply to every model on this computer and come on top of the rules above. Follow them, unless the user asks otherwise in the chat:\n\n${t}`
    : null;
}
