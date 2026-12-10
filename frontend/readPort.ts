// Reads a port the Makefile exports from the repository's .env; runs in Node when a configuration loads.
export function readPort(name: string): number {
  const port = Number(process.env[name]);
  if (!Number.isInteger(port) || port <= 0) {
    throw new Error(`${name} is not set: run the command through the Makefile, which exports .env`);
  }
  return port;
}
