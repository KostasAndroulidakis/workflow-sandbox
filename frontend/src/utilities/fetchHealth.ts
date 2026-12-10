const HEALTH_PATH = "/api/health";

type ReportedDatabaseState = "reachable" | "unreachable";

export interface Health {
  api: "checking" | "reachable" | "unreachable";
  database: "checking" | ReportedDatabaseState | "unknown";
}

export const HEALTH_CHECKING: Health = { api: "checking", database: "checking" };

const API_UNREACHABLE: Health = { api: "unreachable", database: "unknown" };

function isHealthBody(body: unknown): body is { database: ReportedDatabaseState } {
  return (
    typeof body === "object" &&
    body !== null &&
    "database" in body &&
    (body.database === "reachable" || body.database === "unreachable")
  );
}

// The body decides, not the status: when the API is down the dev proxy answers with an error page of its own.
export async function fetchHealth(): Promise<Health> {
  try {
    const response = await fetch(HEALTH_PATH);
    const body: unknown = await response.json();
    return isHealthBody(body) ? { api: "reachable", database: body.database } : API_UNREACHABLE;
  } catch {
    return API_UNREACHABLE;
  }
}
