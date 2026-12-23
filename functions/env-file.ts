/** Sets one NAME=value line in the text of a .env file, leaving the rest untouched. */
export function setValue(text: string, name: string, value: string): string {
  const line = new RegExp(`^${name}=[^\\r\\n]*`, "m");
  if (line.test(text)) return text.replace(line, () => `${name}=${value}`);
  const gap = text === "" || text.endsWith("\n") ? "" : "\n";
  return `${text}${gap}${name}=${value}\n`;
}
