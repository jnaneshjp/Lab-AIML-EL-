import { Compass } from "lucide-react";
import { Link } from "react-router";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";

/** An address that does not belong to any screen. */
export function NotFound() {
  return (
    <EmptyState icon={<Compass aria-hidden />} title="Page not found">
      <p>This address does not belong to any screen.</p>
      <Button asChild variant="primary"><Link to="/dashboard">Go to the dashboard</Link></Button>
    </EmptyState>
  );
}
