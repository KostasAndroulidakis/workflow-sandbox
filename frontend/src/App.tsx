import type { JSX } from "react";

import { HealthStatus } from "./components/HealthStatus";

export function App(): JSX.Element {
  return (
    <main>
      <h1>Reading list</h1>
      <HealthStatus />
    </main>
  );
}
