import { createRoot } from "react-dom/client";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from "@tanstack/react-router";
import { AtlasApp } from "@/components/atlas/atlas-app";
import "@/styles.css";

function Root() {
  return <Outlet />;
}

function SourceNote() {
  return (
    <main className="bg-background text-foreground flex min-h-dvh flex-col gap-4 px-6 py-10">
      <h1 className="font-display text-3xl font-medium">Meridian source</h1>
      <p className="text-muted-foreground max-w-md text-sm leading-relaxed">
        This file is the standalone preview. The project source is on GitHub.
      </p>
      <a
        className="text-sm underline underline-offset-4"
        href="https://github.com/oppongbiopeter/meridian-atlas"
      >
        oppongbiopeter/meridian-atlas
      </a>
      <a className="text-sm underline underline-offset-4" href="#/" onClick={() => history.back()}>
        Back to the atlas
      </a>
    </main>
  );
}

const rootRoute = createRootRoute({ component: Root });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: AtlasApp,
});

const sourceRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/source",
  component: SourceNote,
});

const router = createRouter({
  routeTree: rootRoute.addChildren([indexRoute, sourceRoute]),
  history: createMemoryHistory({ initialEntries: ["/"] }),
});

const root = document.getElementById("root");
if (!root) throw new Error("Missing #root");
createRoot(root).render(<RouterProvider router={router} />);
