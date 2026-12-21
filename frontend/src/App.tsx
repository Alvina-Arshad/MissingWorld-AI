import { lazy, Suspense } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { TourProvider } from "./components/Tour";
import { Card, Empty, Spinner } from "./components/ui";
import { InvestigationProvider } from "./state/Investigation";
import Overview from "./pages/Overview";

const DataWorkspace = lazy(() => import("./pages/DataWorkspace"));
const ClaimInvestigator = lazy(() => import("./pages/ClaimInvestigator"));
const EvidenceGraph = lazy(() => import("./pages/EvidenceGraph"));
const Verification = lazy(() => import("./pages/Verification"));
const Population = lazy(() => import("./pages/Population"));
const RealitySplit = lazy(() => import("./pages/RealitySplit"));
const TippingLab = lazy(() => import("./pages/TippingLab"));
const Robustness = lazy(() => import("./pages/Robustness"));
const Reports = lazy(() => import("./pages/Reports"));
const Optimizer = lazy(() => import("./pages/Optimizer"));
const Repair = lazy(() => import("./pages/Repair"));
const Replay = lazy(() => import("./pages/Replay"));
const Arena = lazy(() => import("./pages/Arena"));
const Reliability = lazy(() => import("./pages/Reliability"));
const Builder = lazy(() => import("./pages/Builder"));
const MultiClaim = lazy(() => import("./pages/MultiClaim"));
const Adversarial = lazy(() => import("./pages/Adversarial"));
const Decision = lazy(() => import("./pages/Decision"));
const Sensitivity = lazy(() => import("./pages/Sensitivity"));
const Certificates = lazy(() => import("./pages/Certificates"));
const Settings = lazy(() => import("./pages/Settings"));
const Methodology = lazy(() => import("./pages/Methodology"));
const Investigate = lazy(() => import("./pages/Investigate"));

function NotFound() {
  return <Card><Empty title="Page not found" action={<Link className="btn-primary" to="/">Back to Overview</Link>}>The page you requested does not exist.</Empty></Card>;
}

export default function App() {
  return (
    <BrowserRouter>
      <InvestigationProvider>
        <TourProvider>
          <Suspense fallback={<div className="p-8"><Spinner /></div>}>
            <Routes>
              <Route element={<Layout />}>
                <Route index element={<Overview />} />
                <Route path="investigate" element={<Investigate />} />
                <Route path="data" element={<DataWorkspace />} />
                <Route path="investigator" element={<ClaimInvestigator />} />
                <Route path="multiclaim" element={<MultiClaim />} />
                <Route path="graph" element={<EvidenceGraph />} />
                <Route path="verification" element={<Verification />} />
                <Route path="population" element={<Population />} />
                <Route path="reality" element={<RealitySplit />} />
                <Route path="adversarial" element={<Adversarial />} />
                <Route path="decision" element={<Decision />} />
                <Route path="sensitivity" element={<Sensitivity />} />
                <Route path="certificates" element={<Certificates />} />
                <Route path="tipping" element={<TippingLab />} />
                <Route path="robustness" element={<Robustness />} />
                <Route path="optimizer" element={<Optimizer />} />
                <Route path="repair" element={<Repair />} />
                <Route path="replay" element={<Replay />} />
                <Route path="arena" element={<Arena />} />
                <Route path="reliability" element={<Reliability />} />
                <Route path="builder" element={<Builder />} />
                <Route path="reports" element={<Reports />} />
                <Route path="settings" element={<Settings />} />
                <Route path="methodology" element={<Methodology />} />
                <Route path="*" element={<NotFound />} />
              </Route>
            </Routes>
          </Suspense>
        </TourProvider>
      </InvestigationProvider>
    </BrowserRouter>
  );
}
