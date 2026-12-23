import { randomBytes } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { hashPassword } from "../functions/auth.ts";
import { setValue } from "../functions/env-file.ts";

/** Asks for the owner password without showing it, and saves only its hash. */

const ENV = new URL("../.env", import.meta.url);
const MIN_LENGTH = 12;

function askHidden(question: string): Promise<string> {
  const { stdin, stdout } = process;
  stdout.write(question);
  stdin.setRawMode(true);
  stdin.setEncoding("utf8");
  stdin.resume();
  return new Promise((resolve) => {
    let typed = "";
    const onData = (chunk: string) => {
      for (const char of chunk) {
        if (char === "\u0003") {
          stdout.write("\nCancelled. Nothing was changed.\n");
          process.exit(1);
        } else if (char === "\r" || char === "\n") {
          stdin.off("data", onData);
          stdin.setRawMode(false);
          stdin.pause();
          stdout.write("\n");
          resolve(typed);
          return;
        } else if (char === "\u007f" || char === "\b") {
          typed = typed.slice(0, -1);
        } else if (char >= " ") {
          typed += char;
        }
      }
    };
    stdin.on("data", onData);
  });
}

function stop(message: string): never {
  console.error(message);
  process.exit(1);
}

if (!process.stdin.isTTY) stop("Run this in your own terminal, so the password stays hidden.");
if (!existsSync(ENV)) stop("No .env file yet. Copy .env.example to .env first.");

const password = await askHidden("New owner password (12 characters or more): ");
if (password.length < MIN_LENGTH) stop("Too short. Nothing was changed.");
if ((await askHidden("Type it again: ")) !== password) stop("They don't match. Nothing was changed.");

let text = readFileSync(ENV, "utf8");
text = setValue(text, "OWNER_PASSWORD_HASH", await hashPassword(password));
text = setValue(text, "SESSION_SECRET", randomBytes(48).toString("base64url"));
writeFileSync(ENV, text);
console.log("Saved the hash to .env. Any earlier login is now signed out.");
