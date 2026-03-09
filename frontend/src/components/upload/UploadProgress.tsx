"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getJobStatus } from "@/lib/api";
import type { JobStatusResponse } from "@/types/takeoff";

const STEP_LABELS = [
  "Extraccion de geometria",
  "Clasificacion de paginas",
  "Extraccion de tablas",
  "Deteccion de perfiles",
  "Calibracion de escala",
  "Emparejamiento espacial",
  "Calculo de cantidades",
  "Validacion de resultados",
  "Generacion de archivos",
];

const PHASES = [
  { name: "Extraction", steps: [1, 2, 3] },
  { name: "Analysis",   steps: [4, 5, 6] },
  { name: "Results",    steps: [7, 8, 9] },
];

interface UploadProgressProps {
  jobId: string;
}

export default function UploadProgress({ jobId }: UploadProgressProps) {
  const router = useRouter();
  const [status, setStatus] = useState<JobStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    const poll = async () => {
      try {
        const data = await getJobStatus(jobId);
        if (cancelled) return;
        setStatus(data);

        if (data.status === "completed") {
          router.push(`/results/${jobId}`);
          return;
        }
        if (data.status === "failed") {
          setError(data.error || "Pipeline failed");
          return;
        }

        setTimeout(poll, 2000);
      } catch {
        if (!cancelled) setError("Lost connection to server");
      }
    };

    poll();
    return () => {
      cancelled = true;
    };
  }, [jobId, router]);

  const currentStep = status?.current_step ?? 0;

  const getPhaseStatus = (phase: typeof PHASES[number]) => {
    const lastStep = phase.steps[phase.steps.length - 1];
    const firstStep = phase.steps[0];
    if (currentStep > lastStep) return "completed";
    if (currentStep >= firstStep) return "active";
    return "pending";
  };

  return (
    <div className="w-full max-w-2xl mx-auto mt-8 animate-fade-in">
      <div className="bg-white rounded-xl border border-border p-8">
        <h3 className="text-lg font-semibold text-steel-900 mb-6 text-center">
          Processing PDF...
        </h3>

        {/* Phase stepper - horizontal on desktop, vertical on mobile */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-center gap-0 mb-8">
          {PHASES.map((phase, idx) => {
            const phaseStatus = getPhaseStatus(phase);
            return (
              <div key={phase.name} className="flex items-center">
                {/* Phase circle + label */}
                <div className="flex flex-col items-center gap-2">
                  <div
                    className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold transition-all duration-500 ${
                      phaseStatus === "completed"
                        ? "bg-success text-white"
                        : phaseStatus === "active"
                        ? "bg-steel-600 text-white ring-4 ring-steel-600/20"
                        : "bg-muted text-muted-foreground"
                    }`}
                  >
                    {phaseStatus === "completed" ? (
                      <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                        <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                      </svg>
                    ) : (
                      idx + 1
                    )}
                  </div>
                  <span
                    className={`text-xs font-medium whitespace-nowrap ${
                      phaseStatus === "active"
                        ? "text-steel-900"
                        : phaseStatus === "completed"
                        ? "text-success"
                        : "text-muted-foreground"
                    }`}
                  >
                    {phase.name}
                  </span>
                </div>

                {/* Connector line */}
                {idx < PHASES.length - 1 && (
                  <div className="hidden sm:block w-20 h-0.5 mx-3 mt-[-1.25rem] relative overflow-hidden rounded-full bg-muted">
                    <div
                      className={`absolute inset-y-0 left-0 rounded-full transition-all duration-700 ease-out ${
                        phaseStatus === "completed"
                          ? "w-full bg-success"
                          : phaseStatus === "active"
                          ? "w-1/2 bg-steel-600 bg-[length:1rem_1rem] bg-[linear-gradient(45deg,rgba(255,255,255,.15)_25%,transparent_25%,transparent_50%,rgba(255,255,255,.15)_50%,rgba(255,255,255,.15)_75%,transparent_75%)] animate-progress-stripe"
                          : "w-0"
                      }`}
                    />
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Current step detail */}
        {currentStep > 0 && currentStep <= STEP_LABELS.length && (
          <div className="text-center space-y-1">
            <p className="text-lg font-semibold text-steel-900">
              {STEP_LABELS[currentStep - 1]}
            </p>
            <p className="text-sm text-muted-foreground tabular-nums">
              Step {currentStep} of {STEP_LABELS.length}
            </p>
          </div>
        )}

        {/* Progress bar */}
        <div className="mt-6 w-full bg-muted rounded-full h-2 overflow-hidden">
          <div
            className="h-full bg-steel-600 rounded-full transition-all duration-700 ease-out"
            style={{ width: `${(currentStep / STEP_LABELS.length) * 100}%` }}
          />
        </div>

        {error && (
          <div className="mt-4 p-3 bg-danger/5 border border-danger/20 rounded-lg text-sm text-danger">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
