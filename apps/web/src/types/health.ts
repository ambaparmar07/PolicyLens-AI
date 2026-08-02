export type ServiceStatus = "healthy" | "degraded" | "unavailable";

export interface HealthResponse {
  api: ServiceStatus;
  postgresql: ServiceStatus;
  weaviate: ServiceStatus;
  version: string;
}
