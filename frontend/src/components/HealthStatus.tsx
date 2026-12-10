import { type JSX, useEffect, useState } from "react";

import { fetchHealth, HEALTH_CHECKING, type Health } from "../utilities/fetchHealth";

export function HealthStatus(): JSX.Element {
  const [health, setHealth] = useState<Health>(HEALTH_CHECKING);

  useEffect(() => {
    void fetchHealth().then(setHealth);
  }, []);

  return (
    <section aria-label="Health">
      <p>API: {health.api}</p>
      <p>Database: {health.database}</p>
    </section>
  );
}
