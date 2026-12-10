import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, test, vi } from "vitest";

import { HealthStatus } from "./HealthStatus";

function stubFetchResponse(status: number, body: string): void {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status })));
}

async function expectLines(apiLine: string, databaseLine: string): Promise<void> {
  await screen.findByText(apiLine);
  screen.getByText(databaseLine);
}

afterEach(cleanup);

test("shows both reachable when the health body says reachable", async () => {
  stubFetchResponse(200, JSON.stringify({ database: "reachable" }));
  render(<HealthStatus />);
  await expectLines("API: reachable", "Database: reachable");
});

test("shows the database unreachable when the health body says unreachable", async () => {
  stubFetchResponse(503, JSON.stringify({ database: "unreachable" }));
  render(<HealthStatus />);
  await expectLines("API: reachable", "Database: unreachable");
});

test("shows the API unreachable when the request fails", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  render(<HealthStatus />);
  await expectLines("API: unreachable", "Database: unknown");
});

test.each([
  { name: "the body is not a health body", status: 502, body: "<html><body>Bad Gateway</body></html>" },
  { name: "the JSON body has no database state", status: 404, body: JSON.stringify({ detail: "Not Found" }) },
  { name: "the JSON body has an unknown database state", status: 200, body: JSON.stringify({ database: "maybe" }) },
])("shows the API unreachable when $name", async ({ status, body }) => {
  stubFetchResponse(status, body);
  render(<HealthStatus />);
  await expectLines("API: unreachable", "Database: unknown");
});
