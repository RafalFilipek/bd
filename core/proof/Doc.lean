/-
  Laws of `doc.blood`, for content of any depth and any size.

  Content is a tree. A list of rows is a map from row id to its fields: the order people see is the ordinary field
  `$pos`, so two contents with the same rows and fields are the same content.
  A change says something about some places (`t`), and nothing about all others.
-/
open Classical
noncomputable section
namespace Bd

variable {K I V : Type}

/-- Content. `obj f`: field `k` holds `f k`, `null` when absent. `rows e g`: row `i` is there when `e i`. -/
inductive Doc (K I V : Type)
  | null
  | val (v : V)
  | obj (f : K → Doc K I V)
  | rows (e : I → Bool) (g : I → K → Doc K I V)

/-- What a change says about one row. -/
inductive Op | leave | gone | fresh | edit
deriving DecidableEq

/-- A change. `put null` removes. For rows, `g` is the content of a `fresh` row, `f` the edits of an `edit` one. -/
inductive Patch (K I V : Type)
  | put (d : Doc K I V)
  | obj (t : K → Bool) (f : K → Patch K I V)
  | rows (o : I → Op) (g : I → K → Doc K I V) (t : I → K → Bool) (f : I → K → Patch K I V)

abbrev D := Doc K I V
abbrev P := Patch K I V

namespace Doc
/-- An object with nothing in it is no value. -/
def mkObj (f : K → Doc K I V) : Doc K I V := if ∀ k, f k = null then null else obj f
def mkRows (e : I → Bool) (g : I → K → Doc K I V) : Doc K I V := if ∀ i, e i = false then null else rows e g
def field : Doc K I V → K → Doc K I V | obj f, k => f k | _, _ => null
def there : Doc K I V → I → Bool | rows e _, i => e i | _, _ => false
def cell : Doc K I V → I → K → Doc K I V | rows _ g, i, k => g i k | _, _, _ => null
/-- Content as the engine keeps it: no empty objects or lists, and nothing inside a row that is not there. -/
def WF : Doc K I V → Prop
  | null => True
  | val _ => True
  | obj f => (∃ k, f k ≠ null) ∧ ∀ k, WF (f k)
  | rows e g => (∃ i, e i = true) ∧ (∀ i k, e i = false → g i k = null) ∧ ∀ i k, WF (g i k)
end Doc
open Doc

/-- `apply` in doc.blood. -/
def app : Doc K I V → Patch K I V → Doc K I V
  | _, .put c => c
  | d, .obj t f => mkObj fun k => if t k then app (d.field k) (f k) else d.field k
  | d, .rows o g t f =>
      mkRows (fun i => match o i with | .leave => d.there i | .gone => false | _ => true)
        (fun i k => match o i with
          | .leave => d.cell i k
          | .gone => null
          | .fresh => g i k
          | .edit => if t i k then app (d.cell i k) (f i k) else d.cell i k)

/-- `inverse` in doc.blood: what was there at every place the change speaks about. -/
def inv : Doc K I V → Patch K I V → Patch K I V
  | d, .put _ => .put d
  | .val v, .obj _ _ => .put (.val v)
  | .rows e g, .obj _ _ => .put (.rows e g)
  | d, .obj t f => .obj t fun k => inv (d.field k) (f k)
  | .val v, .rows _ _ _ _ => .put (.val v)
  | .obj h, .rows _ _ _ _ => .put (.obj h)
  | d, .rows o _ t f =>
      .rows (fun i => if o i = .leave then .leave else if d.there i then (if o i = .edit then .edit else .fresh) else .gone)
        (fun i k => d.cell i k) t (fun i k => inv (d.cell i k) (f i k))

/-- `compose` in doc.blood. -/
def comp : Patch K I V → Patch K I V → Patch K I V
  | _, .put c => .put c
  | .obj t f, .obj t' f' => .obj (fun k => t k || t' k) fun k => if t' k then (if t k then comp (f k) (f' k) else f' k) else f k
  | .put c, .obj t' f' => .put (app c (.obj t' f'))
  | .rows _ _ _ _, .obj t' f' => .put (app null (.obj t' f'))
  | .rows o g t f, .rows o' g' t' f' =>
      .rows (fun i => match o' i with
          | .leave => o i | .gone => .gone | .fresh => .fresh
          | .edit => match o i with | .leave => .edit | .edit => .edit | _ => .fresh)
        (fun i k => match o' i with
          | .fresh => g' i k
          | .edit => (match o i with
              | .fresh => if t' i k then app (g i k) (f' i k) else g i k
              | _ => if t' i k then app null (f' i k) else null)
          | _ => g i k)
        (fun i k => match o' i with
          | .edit => (match o i with | .edit => t i k || t' i k | _ => t' i k)
          | _ => t i k)
        (fun i k => match o' i with
          | .edit => (match o i with
              | .edit => if t' i k then (if t i k then comp (f i k) (f' i k) else f' i k) else f i k
              | _ => f' i k)
          | _ => f i k)
  | .put c, .rows o' g' t' f' => .put (app c (.rows o' g' t' f'))
  | .obj _ _, .rows o' g' t' f' => .put (app null (.rows o' g' t' f'))

/-! ### Reading back what was made -/

@[simp] theorem field_mkObj (f : K → Doc K I V) (k : K) : (mkObj f).field k = f k := by
  unfold mkObj; split
  · rename_i h; simp [Doc.field, h k]
  · rfl
@[simp] theorem there_mkObj (f : K → Doc K I V) (i : I) : (mkObj f).there i = false := by
  unfold mkObj; split <;> rfl
@[simp] theorem cell_mkObj (f : K → Doc K I V) (i : I) (k : K) : (mkObj f).cell i k = null := by
  unfold mkObj; split <;> rfl
@[simp] theorem there_mkRows (e : I → Bool) (g : I → K → Doc K I V) (i : I) : (mkRows e g).there i = e i := by
  unfold mkRows; split
  · rename_i h; simp [Doc.there, h i]
  · rfl
@[simp] theorem field_mkRows (e : I → Bool) (g : I → K → Doc K I V) (k : K) : (mkRows e g).field k = null := by
  unfold mkRows; split <;> rfl
theorem cell_mkRows (e : I → Bool) (g : I → K → Doc K I V) (h : ∀ i k, e i = false → g i k = null) (i : I) (k : K) :
    (mkRows e g).cell i k = g i k := by
  unfold mkRows; split
  · rename_i h'; simp [Doc.cell, h i k (h' i)]
  · rfl

theorem mkObj_field {d : Doc K I V} (w : WF d) (h : ∀ v, d ≠ .val v) (h' : ∀ e g, d ≠ .rows e g) : mkObj d.field = d := by
  cases d with
  | null => simp [mkObj, Doc.field]
  | val v => exact absurd rfl (h v)
  | obj f => obtain ⟨⟨k, hk⟩, _⟩ := w; simp only [mkObj, Doc.field]; rw [if_neg (fun a => hk (a k))]; rfl
  | rows e g => exact absurd rfl (h' e g)
theorem mkRows_self {d : Doc K I V} (w : WF d) (h : ∀ v, d ≠ .val v) (h' : ∀ f, d ≠ .obj f) : mkRows d.there d.cell = d := by
  cases d with
  | null => simp [mkRows, Doc.there]
  | val v => exact absurd rfl (h v)
  | obj f => exact absurd rfl (h' f)
  | rows e g => obtain ⟨⟨i, hi⟩, _⟩ := w; simp only [mkRows, Doc.there, Doc.cell]; rw [if_neg (fun a => by simp [a i] at hi)]; rfl

theorem Doc.WF.field {d : Doc K I V} (w : WF d) (k : K) : WF (d.field k) := by
  cases d <;> simp only [Doc.field, WF] at * ; exact w.2 k
theorem Doc.WF.cell {d : Doc K I V} (w : WF d) (i : I) (k : K) : WF (d.cell i k) := by
  cases d <;> simp only [Doc.cell, WF] at * ; exact w.2.2 i k
theorem Doc.WF.away {d : Doc K I V} (w : WF d) {i : I} (h : d.there i = false) (k : K) : d.cell i k = null := by
  cases d <;> simp only [Doc.cell, Doc.there, WF] at * ; exact w.2.1 i k h
theorem Doc.WF.mkObj {f : K → Doc K I V} (h : ∀ k, WF (f k)) : WF (mkObj f) := by
  unfold Doc.mkObj; split
  · trivial
  · rename_i n; exact ⟨by simpa using n, h⟩
theorem Doc.WF.mkRows {e : I → Bool} {g : I → K → Doc K I V} (h0 : ∀ i k, e i = false → g i k = null) (h : ∀ i k, WF (g i k)) : WF (mkRows e g) := by
  unfold Doc.mkRows; split
  · trivial
  · rename_i n; exact ⟨by simpa using n, h0, h⟩

/-- A change holds only content the engine could keep. -/
def OK : Patch K I V → Prop
  | .put c => WF c
  | .obj _ f => ∀ k, OK (f k)
  | .rows _ g _ f => (∀ i k, WF (g i k)) ∧ ∀ i k, OK (f i k)

/-- Applying a change gives content the engine could keep. -/
theorem app_WF (p : Patch K I V) : ∀ d : Doc K I V, WF d → OK p → WF (app d p) := by
  induction p with
  | put c => intro d _ o; exact o
  | obj t f ih =>
    intro d w o; simp only [app]; apply WF.mkObj; intro k; split
    · exact ih k _ (w.field k) (o k)
    · exact w.field k
  | rows o g t f ih =>
    intro d w ok; simp only [app]; apply WF.mkRows
    · intro i k h; cases hi : o i <;> simp only [hi] at h ⊢ <;> first | exact w.away h k | (simp at h)
    · intro i k; cases hi : o i <;> simp only
      · exact w.cell i k
      · trivial
      · exact ok.1 i k
      · split
        · exact ih i k _ (w.cell i k) (ok.2 i k)
        · exact w.cell i k

/-- LAW 1. Undoing gives back exactly what was there. -/
theorem undo_restores (p : Patch K I V) : ∀ d : Doc K I V, WF d → app (app d p) (inv d p) = d := by
  induction p with
  | put c => intro d _; simp [inv, app]
  | obj t f ih =>
    intro d w
    have main : (∀ v, d ≠ .val v) → (∀ e g, d ≠ .rows e g) → app (app d (.obj t f)) (.obj t fun k => inv (d.field k) (f k)) = d := by
      intro h h'
      conv => rhs; rw [← mkObj_field w h h']
      simp only [app, field_mkObj]; congr 1; funext k
      by_cases hk : t k = true <;> simp [hk, ih k _ (w.field k)]
    cases d with
    | null => exact main (by simp) (by simp)
    | val v => simp [inv, app]
    | obj h => exact main (by simp) (by simp)
    | rows e g => simp [inv, app]
  | rows o g t f ih =>
    intro d w
    have main : (∀ v, d ≠ .val v) → (∀ h, d ≠ .obj h) → app (app d (.rows o g t f))
        (.rows (fun i => if o i = .leave then .leave else if d.there i then (if o i = .edit then .edit else .fresh) else .gone)
          (fun i k => d.cell i k) t (fun i k => inv (d.cell i k) (f i k))) = d := by
      intro h h'
      conv => rhs; rw [← mkRows_self w h h']
      have c : ∀ i k, (app d (.rows o g t f)).cell i k = (match o i with
          | .leave => d.cell i k | .gone => null | .fresh => g i k
          | .edit => if t i k then app (d.cell i k) (f i k) else d.cell i k) := by
        intro i k; simp only [app]; rw [cell_mkRows]
        intro i k hh; cases hi : o i <;> simp only [hi] at hh ⊢ <;> first | exact w.away hh k | (simp at hh)
      have e : ∀ i, (app d (.rows o g t f)).there i = (match o i with | .leave => d.there i | .gone => false | _ => true) := by
        intro i; simp only [app, there_mkRows]
      rw [app]; congr 1
      · funext i; rw [e i]; cases hi : o i <;> cases ht : d.there i <;> simp
      · funext i k; rw [c i k]
        cases hi : o i <;> cases ht : d.there i <;> first | (simp [w.away ht k]; done) | (simp; done) | simp [w.away ht k] | simp
        by_cases hk : t i k = true <;> simp [hk, ih i k _ (w.cell i k)]
    cases d with
    | null => exact main (by simp) (by simp)
    | val v => simp [inv, app]
    | obj h => simp [inv, app]
    | rows e g => exact main (by simp) (by simp)

/-- LAW 2. Two changes one after another are the same as the one composed of them. -/
theorem compose_law (q : Patch K I V) : ∀ (p : Patch K I V) (d : Doc K I V), WF d → OK p → app (app d p) q = app d (comp p q) := by
  induction q with
  | put c => intro p d _ _; cases p <;> simp [comp, app]
  | obj t' f' ih =>
    intro p d w ok
    cases p with
    | put c => simp only [comp, app]
    | obj t f =>
      simp only [comp, app, field_mkObj]; congr 1; funext k
      cases h' : t' k <;> cases h : t k <;> simp [h, h']
      exact ih k (f k) _ (w.field k) (ok k)
    | rows o g t f => simp only [comp, app, field_mkRows]; rfl
  | rows o' g' t' f' ih =>
    intro p d w ok
    cases p with
    | put c => simp only [comp, app]
    | obj t f => simp only [comp, app, there_mkObj, cell_mkObj]; rfl
    | rows o g t f =>
      have c : ∀ i k, (app d (.rows o g t f)).cell i k = (match o i with
          | .leave => d.cell i k | .gone => null | .fresh => g i k
          | .edit => if t i k then app (d.cell i k) (f i k) else d.cell i k) := by
        intro i k; simp only [app]; rw [cell_mkRows]
        intro i k hh; cases hi : o i <;> simp only [hi] at hh ⊢ <;> first | exact w.away hh k | (simp at hh)
      have e : ∀ i, (app d (.rows o g t f)).there i = (match o i with | .leave => d.there i | .gone => false | _ => true) := by
        intro i; simp only [app, there_mkRows]
      simp only [comp]; rw [app]; conv => rhs; rw [app]
      congr 1
      · funext i; rw [e i]; cases h' : o' i <;> cases h : o i <;> simp
      · funext i k; rw [c i k]; cases h' : o' i <;> cases h : o i <;> simp
        cases a' : t' i k <;> cases a : t i k <;> simp
        exact ih i k (f i k) _ (w.cell i k) (ok.2 i k)

/-- Two changes speak about different places. -/
def Apart : Patch K I V → Patch K I V → Prop
  | .obj t f, .obj t' f' => ∀ k, t k = true → t' k = true → Apart (f k) (f' k)
  | .rows o _ t f, .rows o' _ t' f' => ∀ i, o i = .leave ∨ o' i = .leave ∨
      (o i = .edit ∧ o' i = .edit ∧ ∀ k, t i k = true → t' i k = true → Apart (f i k) (f' i k))
  | _, _ => False

/-- LAW 3. Changes of different places can come in either order. -/
theorem apart_commute (p : Patch K I V) : ∀ (q : Patch K I V) (d : Doc K I V), WF d → Apart p q → app (app d p) q = app (app d q) p := by
  induction p with
  | put c => intro q d _ a; cases q <;> simp [Apart] at a
  | obj t f ih =>
    intro q d w a
    cases q with
    | put c => simp [Apart] at a
    | rows => simp [Apart] at a
    | obj t' f' =>
      simp only [app, field_mkObj]; congr 1; funext k
      simp only [Apart] at a
      cases h : t k <;> cases h' : t' k <;> simp
      exact ih k (f' k) _ (w.field k) (a k h h')
  | rows o g t f ih =>
    intro q d w a
    cases q with
    | put c => simp [Apart] at a
    | obj => simp [Apart] at a
    | rows o' g' t' f' =>
      have c : ∀ (o : I → Op) g t f i k, (app d (.rows o g t f)).cell i k = (match o i with
          | .leave => d.cell i k | .gone => null | .fresh => g i k
          | .edit => if t i k then app (d.cell i k) (f i k) else d.cell i k) := by
        intro o g t f i k; simp only [app]; rw [cell_mkRows]
        intro i k hh; cases hi : o i <;> simp only [hi] at hh ⊢ <;> first | exact w.away hh k | (simp at hh)
      have e : ∀ (o : I → Op) (g : I → K → Doc K I V) t f i, (app d (.rows o g t f)).there i = (match o i with | .leave => d.there i | .gone => false | _ => true) := by
        intro o g t f i; simp only [app, there_mkRows]
      rw [app]; conv => rhs; rw [app]
      simp only [Apart] at a
      congr 1
      · funext i; rw [e, e]; rcases a i with h | h | ⟨h, h', _⟩ <;> simp only [h] <;> first | rfl | (cases o' i <;> rfl) | (cases o i <;> rfl) | simp [h']
      · funext i k; rw [c, c]; rcases a i with h | h | ⟨h, h', b⟩
        · simp only [h]
        · simp only [h]
        · simp only [h, h']
          cases x : t i k <;> cases x' : t' i k <;> simp
          exact ih i k (f' i k) _ (w.cell i k) (b k x x')

/-- The change finds the kind of thing it reaches into: an object where it changes fields, a row where it edits one. -/
def Fits : Doc K I V → Patch K I V → Prop
  | _, .put _ => True
  | d, .obj t f => (∀ v, d ≠ .val v) ∧ (∀ e g, d ≠ .rows e g) ∧ ∀ k, t k = true → Fits (d.field k) (f k)
  | d, .rows o _ t f => (∀ v, d ≠ .val v) ∧ (∀ h, d ≠ .obj h) ∧
      ∀ i, o i = .edit → d.there i = true ∧ ∀ k, t i k = true → Fits (d.cell i k) (f i k)

/-- The answer of `inverse` at the places the change speaks about; the rest of the record means nothing. -/
def Same : Patch K I V → Patch K I V → Prop
  | .put a, .put b => a = b
  | .obj t f, .obj t' f' => t = t' ∧ ∀ k, t k = true → Same (f k) (f' k)
  | .rows o g t f, .rows o' g' t' f' => o = o' ∧ (∀ i k, o i = .fresh → g i k = g' i k) ∧
      ∀ i, o i = .edit → ∀ k, t i k = t' i k ∧ (t i k = true → Same (f i k) (f' i k))
  | _, _ => False

theorem Same.rfl' (p : Patch K I V) : Same p p := by
  induction p with
  | put c => simp [Same]
  | obj t f ih => exact ⟨rfl, fun k _ => ih k⟩
  | rows o g t f ih => exact ⟨rfl, fun _ _ _ => rfl, fun i _ k => ⟨rfl, fun _ => ih i k⟩⟩

theorem inv_obj {d : Doc K I V} {t f} (h : ∀ v, d ≠ .val v) (h' : ∀ e g, d ≠ .rows e g) :
    inv d (.obj t f) = .obj t fun k => inv (d.field k) (f k) := by
  cases d with
  | null => rfl | obj => rfl | val v => exact absurd rfl (h v) | rows e g => exact absurd rfl (h' e g)
theorem inv_rows {d : Doc K I V} {o g t f} (h : ∀ v, d ≠ .val v) (h' : ∀ x, d ≠ .obj x) :
    inv d (.rows o g t f) = .rows (fun i => if o i = .leave then .leave else if d.there i then (if o i = .edit then .edit else .fresh) else .gone)
        (fun i k => d.cell i k) t (fun i k => inv (d.cell i k) (f i k)) := by
  cases d with
  | null => rfl | rows => rfl | val v => exact absurd rfl (h v) | obj x => exact absurd rfl (h' x)

/-- LAW 3b. A change somewhere else is never reported as a conflict: what was there at my places stays the same. -/
theorem apart_no_conflict (p : Patch K I V) : ∀ (q : Patch K I V) (d : Doc K I V), WF d → Fits d p → Fits d q → Apart p q →
    Same (inv (app d q) p) (inv d p) := by
  induction p with
  | put c => intro q d _ _ _ a; cases q <;> simp [Apart] at a
  | obj t f ih =>
    intro q d w fp fq a
    cases q with
    | put c => simp [Apart] at a
    | rows => simp [Apart] at a
    | obj t' f' =>
      simp only [Apart] at a
      rw [inv_obj fp.1 fp.2.1, inv_obj (by simp only [app]; unfold mkObj; split <;> simp) (by simp only [app]; unfold mkObj; split <;> simp)]
      refine ⟨rfl, fun k hk => ?_⟩
      simp only [app, field_mkObj]
      cases h' : t' k with
      | false => simp only [Bool.false_eq_true, if_false]; exact Same.rfl' _
      | true => simp only [if_true]; exact ih k (f' k) _ (w.field k) (fp.2.2 k hk) (fq.2.2 k h') (a k hk h')
  | rows o g t f ih =>
    intro q d w fp fq a
    cases q with
    | put c => simp [Apart] at a
    | obj => simp [Apart] at a
    | rows o' g' t' f' =>
      simp only [Apart] at a
      have c : ∀ i k, (app d (.rows o' g' t' f')).cell i k = (match o' i with
          | .leave => d.cell i k | .gone => null | .fresh => g' i k
          | .edit => if t' i k then app (d.cell i k) (f' i k) else d.cell i k) := by
        intro i k; simp only [app]; rw [cell_mkRows]
        intro i k hh; cases hi : o' i <;> simp only [hi] at hh ⊢ <;> first | exact w.away hh k | (simp at hh)
      have e : ∀ i, (app d (.rows o' g' t' f')).there i = (match o' i with | .leave => d.there i | .gone => false | _ => true) := by
        intro i; simp only [app, there_mkRows]
      rw [inv_rows fp.1 fp.2.1, inv_rows (by simp only [app]; unfold mkRows; split <;> simp) (by simp only [app]; unfold mkRows; split <;> simp)]
      have there : ∀ i, o i ≠ .leave → (app d (.rows o' g' t' f')).there i = d.there i := by
        intro i hi; rw [e i]
        rcases a i with h | h | ⟨_, h, _⟩
        · exact absurd h hi
        · simp [h]
        · simp [h, (fq.2.2 i h).1]
      refine ⟨?_, ?_, ?_⟩
      · funext i; by_cases hi : o i = .leave
        · simp [hi]
        · simp [hi, there i hi]
      · intro i k hf
        have hn : o i ≠ .leave := by intro h; simp [h] at hf
        have hne : o i ≠ .edit := by intro h; simp [h] at hf; split at hf <;> simp at hf
        show (app d (.rows o' g' t' f')).cell i k = d.cell i k
        rw [c i k]; rcases a i with h | h | ⟨h, _, _⟩
        · exact absurd h hn
        · simp [h]
        · exact absurd h hne
      · intro i he k; refine ⟨rfl, fun hk => ?_⟩
        have hi : o i = .edit := by
          by_cases h1 : o i = .leave
          · simp [h1] at he
          · by_cases h2 : o i = .edit
            · exact h2
            · simp [h1, h2] at he; split at he <;> simp at he
        show Same (inv ((app d (.rows o' g' t' f')).cell i k) (f i k)) (inv (d.cell i k) (f i k))
        rw [c i k]; rcases a i with h | h | ⟨_, h', b⟩
        · simp [h] at hi
        · simp only [h]; exact Same.rfl' _
        · simp only [h']
          cases x' : t' i k with
          | false => simp only [Bool.false_eq_true, if_false]; exact Same.rfl' _
          | true => simp only [if_true]; exact ih i k (f' i k) _ (w.cell i k) ((fp.2.2 i hi).2 k hk) ((fq.2.2 i h').2 k x') (b k hk x')

end Bd

#print axioms Bd.undo_restores
#print axioms Bd.compose_law
#print axioms Bd.apart_commute
#print axioms Bd.apart_no_conflict
