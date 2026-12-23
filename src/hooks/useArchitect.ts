"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { toast } from "sonner";
import { apiFetch, extractErrorMessage, notifyBlueprintsUpdated } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";

const SESSION_KEY = "architect-ai-state";

export interface MCQOption {
  label: string;
  description: string;
}

export interface MCQuestion {
  id: string;
  category: string;
  question: string;
  options: MCQOption[];
  suggestions?: string[];
}

export interface ArchitectureEntry {
  category: string;
  selection: string;
  details?: {
    credentials?: string[];
    apis?: string[];
    libraries?: string[];
    services?: string[];
  };
}

export interface ImplementationStep {
  step: number;
  title: string;
  description: string;
}

export interface GuideData {
  projectStructure: string[];
  implementationSteps: ImplementationStep[];
  deploymentSteps: string[];
  envVars: string[];
}

export function useArchitect() {
  const { user } = useAuth();
  const [idea, setIdea] = useState("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [currentQuestion, setCurrentQuestion] = useState<MCQuestion | null>(null);
  const [architecture, setArchitecture] = useState<ArchitectureEntry[]>([]);
  const [completedCategories, setCompletedCategories] = useState<string[]>([]);
  const [remainingCategories, setRemainingCategories] = useState<string[]>([]);
  const [guide, setGuide] = useState<GuideData | null>(null);
  const [isGeneratingGuide, setIsGeneratingGuide] = useState(false);
  const [phase, setPhase] = useState<"input" | "deciding" | "complete">("input");
  const [blueprintId, setBlueprintId] = useState<string | null>(null);
  const [customCategories, setCustomCategories] = useState<string[]>([]);
  const restoredRef = useRef(false);
  const isSyncingRef = useRef(false);

  // ── Persist state to localStorage so refreshes don't lose progress ──
  const persistState = useCallback(
    (
      overrides?: Partial<{
        idea: string;
        architecture: ArchitectureEntry[];
        completedCategories: string[];
        remainingCategories: string[];
        guide: GuideData | null;
        phase: string;
        currentQuestion: MCQuestion | null;
        blueprintId: string | null;
      }>
    ) => {
      try {
        const state = {
          idea: overrides?.idea ?? idea,
          architecture: overrides?.architecture ?? architecture,
          completedCategories: overrides?.completedCategories ?? completedCategories,
          remainingCategories: overrides?.remainingCategories ?? remainingCategories,
          guide: overrides?.guide ?? guide,
          phase: overrides?.phase ?? phase,
          currentQuestion: overrides?.currentQuestion ?? currentQuestion,
          blueprintId: overrides?.blueprintId ?? blueprintId,
          customCategories,
        };
        localStorage.setItem(SESSION_KEY, JSON.stringify(state));
      } catch {
        // localStorage may be unavailable
      }
    },
    [
      idea,
      architecture,
      completedCategories,
      remainingCategories,
      guide,
      phase,
      currentQuestion,
      blueprintId,
      customCategories,
    ]
  );

  // ── Restore state from localStorage on mount ──
  useEffect(() => {
    if (restoredRef.current) return;
    restoredRef.current = true;
    try {
      const saved = localStorage.getItem(SESSION_KEY);
      if (!saved) return;
      const state = JSON.parse(saved);
      if (state.idea) setIdea(state.idea);
      if (state.architecture?.length) setArchitecture(state.architecture);
      if (state.completedCategories?.length) setCompletedCategories(state.completedCategories);
      if (state.remainingCategories?.length) setRemainingCategories(state.remainingCategories);
      if (state.guide) setGuide(state.guide);
      if (state.phase && state.phase !== "input") setPhase(state.phase);
      if (state.currentQuestion) setCurrentQuestion(state.currentQuestion);
      if (state.blueprintId) setBlueprintId(state.blueprintId);
      if (state.customCategories?.length) setCustomCategories(state.customCategories);
    } catch {
      // Ignore parse errors
    }
  }, []);

  // ── Auto-save state to localStorage on every meaningful change ──
  useEffect(() => {
    if (!restoredRef.current) return;
    if (phase === "input" && !idea) return;
    try {
      const state = {
        idea,
        architecture,
        completedCategories,
        remainingCategories,
        guide,
        phase,
        currentQuestion,
        blueprintId,
        customCategories,
      };
      localStorage.setItem(SESSION_KEY, JSON.stringify(state));
    } catch {
      // localStorage may be unavailable
    }
  }, [
    idea,
    architecture,
    completedCategories,
    remainingCategories,
    guide,
    phase,
    currentQuestion,
    blueprintId,
    customCategories,
  ]);

  // Save blueprint to Python FastAPI backend
  const saveBlueprint = useCallback(
    async (
      currentIdea: string,
      currentArch: ArchitectureEntry[],
      currentCompleted: string[],
      currentRemaining: string[],
      currentGuide: GuideData | null,
      currentPhase: string,
      currentBlueprintId: string | null,
      question: MCQuestion | null = null
    ) => {
      if (!user) return currentBlueprintId;
      try {
        const payload = {
          name: currentIdea || "New Architecture",
          idea: currentIdea,
          architecture: currentArch,
          completed_categories: currentCompleted,
          remaining_categories: currentRemaining,
          custom_categories: customCategories,
          current_question: question,
          guide: currentGuide,
          phase: currentPhase,
        };

        const path = currentBlueprintId
          ? `/api/blueprints/${currentBlueprintId}`
          : "/api/blueprints";
        const method = currentBlueprintId ? "PATCH" : "POST";

        const res = await apiFetch(path, {
          method,
          body: JSON.stringify(payload),
        });
        if (!res.ok) return currentBlueprintId;
        const saved = await res.json();
        notifyBlueprintsUpdated();
        return (saved?.id as string) || currentBlueprintId;
      } catch (err) {
        console.error("Failed to save blueprint:", err);
        return currentBlueprintId;
      }
    },
    [user, customCategories]
  );

  const activeAbortRef = useRef<AbortController | null>(null);

  const callArchitectAPI = useCallback(async (body: Record<string, unknown>) => {
    if (activeAbortRef.current) {
      activeAbortRef.current.abort();
    }
    const abortController = new AbortController();
    activeAbortRef.current = abortController;

    const MAX_RETRIES = 3;
    const RETRY_DELAYS = [1000, 2000, 4000];

    for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
      try {
        const res = await apiFetch("/api/architect-ai", {
          method: "POST",
          body: JSON.stringify(body),
          signal: abortController.signal,
        });

        if (res.status === 429 || res.status === 503) {
          if (attempt < MAX_RETRIES) {
            const delay = RETRY_DELAYS[attempt] + Math.random() * 500;
            await new Promise((resolve) => setTimeout(resolve, delay));
            continue;
          }
        }

        if (!res.ok) {
          const errData = await res.json().catch(() => ({ error: "Request failed" }));
          throw new Error(extractErrorMessage(errData, `Request failed with status ${res.status}`));
        }

        return res.json();
      } catch (err: unknown) {
        const error = err as Error;
        if (error.name === "AbortError") {
          throw new Error("Request was cancelled");
        }
        if (attempt < MAX_RETRIES && error.message?.includes("fetch")) {
          const delay = RETRY_DELAYS[attempt] + Math.random() * 500;
          await new Promise((resolve) => setTimeout(resolve, delay));
          continue;
        }
        throw error;
      }
    }
    throw new Error("Request failed after multiple retries. Please try again.");
  }, []);

  const analyzeIdea = useCallback(
    async (userIdea: string) => {
      setIdea(userIdea);
      setIsAnalyzing(true);
      setPhase("deciding");
      try {
        const data = await callArchitectAPI({ action: "analyze", idea: userIdea });

        const cats = (data?.categories as string[]) || [];
        const remaining = cats.slice(1);
        setRemainingCategories(remaining);
        const question = (data?.question as MCQuestion) || null;
        if (question) {
          setCurrentQuestion(question);
        } else {
          setPhase("input");
          toast.error("Could not generate architecture questions. Please try again.");
          return;
        }

        const id = await saveBlueprint(userIdea, [], [], remaining, null, "deciding", null, question);
        if (id) setBlueprintId(id);
      } catch (err: unknown) {
        console.error("Analysis failed:", err);
        setPhase("input");
        setCurrentQuestion(null);
        const msg = err instanceof Error ? err.message : "Analysis failed";
        toast.error(msg);
      } finally {
        setIsAnalyzing(false);
      }
    },
    [saveBlueprint, callArchitectAPI]
  );

  const selectOption = useCallback(
    async (_questionId: string, category: string, selection: string) => {
      setIsAnalyzing(true);
      const newEntry: ArchitectureEntry = { category, selection };
      const updatedArch = [...architecture, newEntry];
      const updatedCategories = [...completedCategories, category];
      setArchitecture(updatedArch);
      setCompletedCategories(updatedCategories);

      const updatedRemaining = remainingCategories.filter((c) => c !== category);
      setRemainingCategories(updatedRemaining);

      try {
        const data = await callArchitectAPI({
          action: "next_question",
          idea,
          decisions: updatedArch,
          completedCategories: updatedCategories,
          remainingCategories: updatedRemaining,
        });

        let finalArch = updatedArch;
        let nextQuestion: MCQuestion | null = null;
        if (data?.question) {
          nextQuestion = data.question as MCQuestion;
          setCurrentQuestion(nextQuestion);
        }
        if (data?.details) {
          finalArch = [...updatedArch];
          finalArch[finalArch.length - 1] = {
            ...finalArch[finalArch.length - 1],
            details: data.details,
          };
          setArchitecture(finalArch);
        }

        let newPhase: "deciding" | "complete" = "deciding";
        if (data?.complete) {
          setCurrentQuestion(null);
          nextQuestion = null;
          setPhase("complete");
          newPhase = "complete";
        }

        const id = await saveBlueprint(
          idea,
          finalArch,
          updatedCategories,
          updatedRemaining,
          null,
          newPhase,
          blueprintId,
          nextQuestion
        );
        if (id) setBlueprintId(id);
      } catch (err: unknown) {
        console.error("Next question failed:", err);
        const msg = err instanceof Error ? err.message : "Failed to fetch next question";
        toast.error(msg);
      } finally {
        setIsAnalyzing(false);
      }
    },
    [
      idea,
      architecture,
      completedCategories,
      remainingCategories,
      blueprintId,
      saveBlueprint,
      callArchitectAPI,
    ]
  );

  const addCategory = useCallback(
    (category: string) => {
      if (!completedCategories.includes(category) && !remainingCategories.includes(category)) {
        setRemainingCategories((prev) => [...prev, category]);
        setCustomCategories((prev) => [...prev, category]);
      }
    },
    [completedCategories, remainingCategories]
  );

  const generateGuide = useCallback(async () => {
    setIsGeneratingGuide(true);
    try {
      const data = await callArchitectAPI({
        action: "generate_guide",
        idea,
        decisions: architecture,
      });
      if (data?.guide) {
        setGuide(data.guide);
        await saveBlueprint(
          idea,
          architecture,
          completedCategories,
          remainingCategories,
          data.guide,
          "complete",
          blueprintId,
          null
        );
      }
    } catch (err: unknown) {
      console.error("Guide generation failed:", err);
      const msg = err instanceof Error ? err.message : "Guide generation failed";
      toast.error(msg);
    } finally {
      setIsGeneratingGuide(false);
    }
  }, [
    idea,
    architecture,
    completedCategories,
    remainingCategories,
    blueprintId,
    saveBlueprint,
    callArchitectAPI,
  ]);

  const reset = useCallback(() => {
    setIdea("");
    setCurrentQuestion(null);
    setArchitecture([]);
    setCompletedCategories([]);
    setRemainingCategories([]);
    setGuide(null);
    setPhase("input");
    setIsGeneratingGuide(false);
    setBlueprintId(null);
    setCustomCategories([]);
    try {
      localStorage.removeItem(SESSION_KEY);
    } catch {
      // Ignore
    }
  }, []);

  const loadBlueprint = useCallback(
    async (id: string) => {
      if (!user) return;
      try {
        const res = await apiFetch(`/api/blueprints/${id}`);
        if (!res.ok) {
          toast.error("Failed to load blueprint");
          return;
        }
        const data = await res.json();
        setIdea(data.idea || "");
        setArchitecture(data.architecture || []);
        setCompletedCategories(data.completed_categories || []);
        setRemainingCategories(data.remaining_categories || []);
        setCustomCategories(data.custom_categories || []);
        setCurrentQuestion(data.current_question || null);
        setGuide(data.guide || null);
        setPhase(data.phase || "input");
        setBlueprintId(id);
      } catch (err) {
        console.error("Failed to load blueprint:", err);
      }
    },
    [user]
  );

  // Sync guest session to Python backend when a user signs in
  useEffect(() => {
    if (!user || !restoredRef.current || !idea || blueprintId || isSyncingRef.current) return;
    isSyncingRef.current = true;
    (async () => {
      try {
        const res = await apiFetch("/api/blueprints/sync", {
          method: "POST",
          body: JSON.stringify({
            name: idea || "New Architecture",
            idea,
            architecture,
            completed_categories: completedCategories,
            remaining_categories: remainingCategories,
            custom_categories: customCategories,
            current_question: currentQuestion,
            guide,
            phase,
          }),
        });
        if (!res.ok) return;
        const synced = await res.json();
        if (synced?.id) {
          setBlueprintId(synced.id);
          try {
            const saved = localStorage.getItem(SESSION_KEY);
            if (saved) {
              const state = JSON.parse(saved);
              state.blueprintId = synced.id;
              localStorage.setItem(SESSION_KEY, JSON.stringify(state));
            }
          } catch {
            // Ignore
          }
          notifyBlueprintsUpdated();
          toast.success("Guest session synced to your account!");
        }
      } catch (err) {
        console.error("Failed to sync guest session:", err);
      } finally {
        isSyncingRef.current = false;
      }
    })();
  }, [
    user,
    idea,
    blueprintId,
    architecture,
    completedCategories,
    remainingCategories,
    customCategories,
    currentQuestion,
    guide,
    phase,
  ]);

  return {
    idea,
    phase,
    isAnalyzing,
    currentQuestion,
    architecture,
    completedCategories,
    remainingCategories,
    guide,
    isGeneratingGuide,
    analyzeIdea,
    selectOption,
    addCategory,
    generateGuide,
    reset,
    loadBlueprint,
    blueprintId,
    persistState,
  };
}
