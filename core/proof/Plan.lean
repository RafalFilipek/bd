/-
  The plan, for any number of entities, steps and rules (`judge`, `check_around` in engine.blood; `catch_one`,
  `preview` in store.blood). Entities, contents and rules are arbitrary here; Doc.lean is about what is inside one.
-/
open Classical
noncomputable section
namespace Bd.Plan

-- `S`: published content of every entity plus what executed steps have recorded for whoever undoes them.
variable {S Step : Type}

section Clock
variable (exec : S → Step → S)          -- take a step
variable (free : S → Step → Prop)       -- it finds what its author saw
variable (ok : S → Prop)                -- every rule of the application holds
variable (at_ : Step → Nat)

/-- What `judge` demands before a write is accepted. -/
def Good : S → List Step → Prop
  | _, [] => True
  | s, x :: rest => free s x ∧ ok (exec s x) ∧ Good (exec s x) rest

def run : S → List Step → S
  | s, [] => s
  | s, x :: rest => run (exec s x) rest

/-- LAW 4. Once a plan is accepted, no step fails when its time comes: however far the clock has gone, the step that
    is next finds what its author saw, the rules hold after it, and the rest of the plan is still good. -/
theorem clock_never_fails (s : S) (done : List Step) (x : Step) (rest : List Step) (h : Good exec free ok s (done ++ x :: rest)) :
    free (run exec s done) x ∧ ok (run exec s (done ++ [x])) ∧ Good exec free ok (run exec s (done ++ [x])) rest := by
  induction done generalizing s with
  | nil => exact h
  | cons a as ih => exact ih _ h.2.2

/-- The content at moment `t`: the steps of the plan that are due by then. -/
def view (s : S) (plan : List Step) (t : Nat) : S := run exec s (plan.filter fun x => at_ x ≤ t)

theorem run_append (s : S) (a b : List Step) : run exec s (a ++ b) = run exec (run exec s a) b := by
  induction a generalizing s with
  | nil => rfl
  | cons x xs ih => exact ih _

/-- LAW 5. The preview tells the truth: what is shown today for a moment `t` is what readers get at `t`, no matter when,
    or in how many goes, the due steps are folded in. -/
theorem preview_true (s : S) (plan : List Step) (u t : Nat) (h : u ≤ t) (sorted : plan.Pairwise fun a b => at_ a ≤ at_ b) :
    view exec at_ (view exec at_ s plan u) (plan.filter fun x => ¬ at_ x ≤ u) t = view exec at_ s plan t := by
  unfold view; rw [← run_append]; congr 1
  induction plan with
  | nil => rfl
  | cons x xs ih =>
    rw [List.pairwise_cons] at sorted
    by_cases hx : at_ x ≤ u
    · simp [hx, Nat.le_trans hx h]; simpa using ih sorted.2
    · have none : xs.filter (fun y => decide (at_ y ≤ u)) = [] := by
        rw [List.filter_eq_nil_iff]; intro y hy; have := sorted.1 y hy; simp; omega
      have all : xs.filter (fun y => decide (¬ at_ y ≤ u)) = xs := by
        rw [List.filter_eq_self]; intro y hy; have := sorted.1 y hy; simp; omega
      simp only [List.filter_cons, hx, decide_false, Bool.false_eq_true, if_false, not_false_eq_true, decide_true, if_true, none, all, List.nil_append]
end Clock

section Checks
variable {E C : Type}
variable (refs : E → C → E → Prop)      -- entity, its content, what it points at
variable (rule : E → (E → C) → Prop)    -- everything the application demands of an entity

/-- The one thing asked of an application: a rule looks at the entity itself and at what it points at, nothing else. -/
def Local : Prop := ∀ e (X Y : E → C), X e = Y e → (∀ r, refs e (X e) r → X r = Y r) → (rule e X → rule e Y)

/-- LAW 6. Checking only around a write is as good as checking everything.
    `X k`, `Y k`: the contents after step `k` without and with the write. `W`: the entities the write speaks about.
    `ch k`: the entities step `k` changes. `chk`: what `check_around` looks at passed. -/
theorem scoped_checks_suffice (loc : Local refs rule) (X Y : Nat → E → C) (W : E → Prop) (ch : Nat → E → Prop)
    (before : ∀ k e, rule e (X k))
    (outside : ∀ k e, ¬ W e → X k e = Y k e)
    (still : ∀ k e, ¬ ch (k+1) e → Y k e = Y (k+1) e)
    (first : ∀ e, (W e ∨ ∃ r, refs e (Y 0 e) r ∧ W r) → rule e (Y 0))
    (chk : ∀ k e, (W e ∨ ∃ r, refs e (Y (k+1) e) r ∧ W r) → (ch (k+1) e ∨ ∃ r, refs e (Y (k+1) e) r ∧ ch (k+1) r) → rule e (Y (k+1))) :
    ∀ k e, rule e (Y k) := by
  have far : ∀ k e, ¬ (W e ∨ ∃ r, refs e (Y k e) r ∧ W r) → rule e (Y k) := by
    intro k e h
    have he : ¬ W e := fun w => h (.inl w)
    refine loc e (X k) (Y k) (outside k e he) (fun r hr => outside k r fun w => h (.inr ⟨r, ?_, w⟩)) (before k e)
    rw [← outside k e he]; exact hr
  intro k
  induction k with
  | zero => intro e; by_cases h : W e ∨ ∃ r, refs e (Y 0 e) r ∧ W r
            · exact first e h
            · exact far 0 e h
  | succ k ih =>
    intro e
    by_cases h : W e ∨ ∃ r, refs e (Y (k+1) e) r ∧ W r
    · by_cases m : ch (k+1) e ∨ ∃ r, refs e (Y (k+1) e) r ∧ ch (k+1) r
      · exact chk k e h m
      · have he : ¬ ch (k+1) e := fun c => m (.inl c)
        refine loc e (Y k) (Y (k+1)) (still k e he) (fun r hr => still k r fun c => m (.inr ⟨r, ?_, c⟩)) (ih e)
        rw [← still k e he]; exact hr
    · exact far (k+1) e h
end Checks
section Model
variable (exec : S → Step → S) (model : S → S)     -- take a step of the plan; the step of the model, on all content
variable (lift : S → Step → Step)                  -- the rewritten step, over the content it is going to find
variable (leads : ∀ s x, exec (model s) (lift s x) = model (exec s x))   -- Doc.lean, `lift_leads`

/-- `rewrite` in start.blood: each step of the plan over what the steps before it leave. -/
def liftAll : S → List Step → List Step
  | _, [] => []
  | s, x :: rest => lift s x :: liftAll (exec s x) rest

include leads in
/-- LAW 10. After a new model the future is the old future in the new model: after any number of steps of the
    rewritten plan the content is what the step of the model makes of the content the old plan would have led to. -/
theorem model_keeps_the_future (s : S) (plan : List Step) (n : Nat) :
    run exec (model s) ((liftAll exec lift s plan).take n) = model (run exec s (plan.take n)) := by
  induction plan generalizing s n with
  | nil => simp [liftAll, run]
  | cons x xs ih =>
    cases n with
    | zero => rfl
    | succ n => simp only [liftAll, List.take_succ_cons, run, leads]; exact ih _ n
end Model
end Bd.Plan

#print axioms Bd.Plan.clock_never_fails
#print axioms Bd.Plan.preview_true
#print axioms Bd.Plan.scoped_checks_suffice
#print axioms Bd.Plan.model_keeps_the_future
