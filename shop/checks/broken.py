"""Breaks the core on purpose, one rule at a time, and demands that the checks notice.

    broken.py             every rule, about 20 minutes; needs what run.sh needs, and run.sh to have run before
    broken.py plan name   only these

Each broken copy is built in /tmp/bd_broken, never in the repository. `healthy` is the untouched code: it must pass."""
import os, pathlib, queue, shutil, subprocess, sys, threading
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = pathlib.Path('/tmp/bd_broken')
W = '/tmp/bd_check'
# name: (the rule, file in core/, text, what it becomes, the check to try first)
RULES = {
    'conflict': ('Nobody overwrites what they have not seen', 'engine.blood',
        'if now != s.changes[i].was {',
        'if false {'),
    'approval': ('Nothing goes out without the approvals it needs', 'engine.blood',
        'if needed > s.agreed {',
        'if false {'),
    'approval_plan': ('Approvals are counted from the state at the moment of entry', 'engine.blood',
        '        ask_consent(w.plan[i], mut out)\n',
        ''),
    'approval_version': ('A changed draft loses its approvals', 'store.blood',
        'where cset = $id and ver = $ver")?\n        let world',
        'where cset = $id and ver <= $ver")?\n        let world'),
    'approval_own': ('An author does not approve their own draft', 'store.blood',
        'if s.author == who {',
        'if false {'),
    'plan_rules': ('A planned step can always be taken', 'engine.blood',
        '        check_around(w.docs, w.plan[i].changes, write, not_written, w.plan[i].id, mut out)\n',
        ''),
    'plan_undo': ('The end of a promotion gives back what was there', 'engine.blood',
        '        if w.plan[i].undoes is .Some(of) { fill_undo(mut w.plan, i, of) }\n        take_step',
        '        take_step'),
    'plan_found': ('The end knows what the start really found', 'store.blood',
        "where c.undoes = $set and c.state = 'planned' and r.cset",
        'where false and c.undoes = $set and r.cset'),
    'clock_exact': ('A change enters exactly at its moment', 'store.blood',
        'and at_ms <= now_ms()',
        'and at_ms < now_ms()'),
    'undo_conflict': ('Undoing keeps the later work of others', 'store.blood',
        '.Some(id), ENOUGH, w, mut world)?',
        '.Some(id), ENOUGH, When { at: w.at, until: w.until, accept: true, dry_run: w.dry_run }, mut world)?'),
    'undo_end': ('An undone promotion does not end again', 'store.blood',
        'if world.plan[i].undoes != .Some(id) { left.push',
        'if true { left.push'),
    'refs': ('What something points at cannot be deleted', 'engine.blood',
        'if change_at(write, refs[k]) is .Some(w) && touches(write[w].patch, Rules.seen_from_outside(refs[k])) { whole = true }',
        'let _ = write'),
    'refs_plan': ('Nor what something will point at', 'store.blood',
        '        out.refs = std.json.encode(refs_in(step.changes, false))\n',
        ''),
    'refs_end': ('Nor what something will point at again after a promotion', 'store.blood',
        '            save_refs(tx, r.id, ids, refs_in(world.plan[i].changes, false))?\n',
        ''),
    'scope': ('Checking only the surroundings of a change misses nothing', 'engine.blood',
        'let due = moved && (whole || mine is .Some(_))',
        'let due = moved && mine is .Some(_)'),
    'names': ('One address belongs to one offer', 'engine.blood',
        'if taken.get_view(mine[k]) is .Some(other) {',
        'if false && taken.get_view(mine[k]) is .Some(other) {'),
    'names_plan': ('Also in the future', 'engine.blood',
        '        if w.names { check_names(w.docs, w.plan[i].id, mut out) }\n',
        ''),
    'names_lock': ('Also when two people write at once', 'store.blood',
        'for i in 0..names.len() { hold.push(names[i].clone()) }',
        ''),
    'lock': ('Simultaneous writes are not lost', 'store.blood',
        'collate \\"C\\" for share',
        'collate \\"C\\"'),
    'list_plan': ('A list for tomorrow shows tomorrow', 'index.blood',
        'next[n].from = at;',
        'next[n].from = 0;'),
    'list_write': ('A list agrees with the content', 'index.blood',
        'if depth == def.each.len() { return false }\n    let (said, k)',
        'return false\n    let (said, k)'),
    'list_withdraw': ('Also after a plan is withdrawn', 'store.blood',
        '        save_index(tx, defs, before, after)?\n        let _ = tx.exec(sql"delete from refs where cset in (select id from cset where undoes = $id and state = \'planned\')")?\n        let _ = tx.exec(sql"delete from cset',
        '        let _ = tx.exec(sql"delete from refs where cset in (select id from cset where undoes = $id and state = \'planned\')")?\n        let _ = tx.exec(sql"delete from cset'),
    'split': ('Splitting a draft loses nothing', 'store.blood',
        'a.was = if a.was is .Null { w.clone() } else { compose(a.was, w) }',
        'a.was = w.clone()'),
    'dry_run': ('A dry run writes nothing', 'store.blood',
        '    if w.dry_run { fail Refused.WrongState("dry_run") }\n',
        ''),
    'script_lock': ('A script counts from what is there when it writes', 'store.blood',
        'if !same_changes(cs, again) { fail sql.Error.Busy }',
        ''),
    'script_twice': ('Two lines on one place are an error', 'batch.blood',
        'if !apart(out, p) {',
        'if false {'),
    'script_round': ('Prices round to the cent, halves away from zero', 'batch.blood',
        'places, decimal.Rounding.HalfAwayFromZero',
        'places, decimal.Rounding.HalfEven'),
    'script_percent': ('Minus 15% is 15% of the left side', 'batch.blood',
        'a.checked_sub(a.checked_mul(b)?)?',
        'a.checked_sub(b)?'),
    'script_filter': ('A filter wants all of its tests at once', 'batch.blood',
        '        if !ok { return false }\n',
        '        if ok { return true }\n'),
    'if_match': ('If-Match refuses a stale version', 'store.blood',
        'if live is .Null || (v != 0 && v != ver)',
        'if live is .Null'),
    'lists_remade': ('Lists made again know the plan too', 'start.blood',
        'docs: docs_of(tx, ids)?, plan: load_plan(tx, ids)? }\n        let all',
        'docs: docs_of(tx, ids)?, plan: [] }\n        let all'),
    'seen_each': ('What was seen of one entity says nothing about another in the same set', 'store.blood',
        'own_was: r.own_was }\n        if i > 0',
        'own_was: if i > 0 && rows[i - 1].cset == r.cset { out[out.len() - 1].changes[0].own_was } else { r.own_was } }\n        if i > 0'),
    'circle': ('Two that point at each other can be written', 'engine.blood',
        ' && touches(write[w].patch, Rules.seen_from_outside(refs[k]))',
        '', 'new model'),
    'model_way': ('A change means after a new model what it meant before', 'start.blood',
        'out = lift(ms[i], id, out, a[i + 1], b[i + 1])?',
        '{ let _ = a; let _ = b; out = remodel_change(ms[i], id, out)? }', 'new model'),
    'model_saw': ('A conflict stays a conflict', 'start.blood',
        'stages(ms, c.id, apply(live.clone(), c.was), mut used)?',
        'stages(ms, c.id, live, mut used)?', 'new model'),
    'model_undo': ('What was published before a new model can still be undone', 'start.blood',
        '    out.undo = lift_all(ms, c.id, c.undo, a, stages(ms, c.id, found, mut used)?)?\n',
        '    let _ = found\n', 'new model'),
    'model_fits': ('Content that does not fit stops a new model', 'start.blood',
        'audit(mut world, mine, mut held, mut bad)',
        '{ let _ = world; let _ = mine }', 'new model'),
    'model_names': ('So do two with one name, at any time', 'start.blood',
        '    names_taken(mut held, mut bad)\n',
        '', 'new model'),
    'model_points': ('What points where is counted anew', 'start.blood',
        'place_refs(mut refs, plan[i].id, c.id, apply(Doc.Null, c.patch))',
        'let _ = c', 'new model'),
    'model_same_step': ('A step that has run is not changed', 'start.blood',
        'if done[i] != steps[i] {',
        'if false {', 'under way'),
    'model_old_write': ('A program with another model does not write', 'store.blood',
        '    if clock.model != Rules.version() { fail sql.Error.MigrationMismatch { version: 0 } }\n',
        '', 'new model'),
    'model_old_draft': ('Nor put anything in a draft', 'store.blood',
        '    if have != Rules.version() { fail sql.Error.MigrationMismatch { version: 0 } }\n',
        '    let _ = have\n', 'new model'),
    'model_alone': ('Nobody writes while the model changes', 'start.blood',
        '            let _ = tx.exec(sql"lock table entity, cset, change in exclusive mode")?\n',
        '', 'under way'),
    'model_rehearse': ('A rehearsal leaves nothing behind', 'start.blood',
        'let names = ["entity", "cset", "change", "refs", "meta"]',
        'let names: Vec<str> = []', 'new model'),
}
# From the quickest to the slowest; the first one that notices is enough.
CHECKS = [('old_bugs', 'python3 old_bugs.py', 120), ('features', 'python3 features.py', 60), ('variants', 'python3 variants.py', 60), ('meanwhile', 'python3 meanwhile.py', 60), ('model', 'python3 conform.py 1 4', 400),
    ('scripts', 'python3 batch_stories.py 0 40', 200), ('together', f'python3 together.py 60 && {W}/order < {W}/hist$N.jsonl', 200),
    ('new model', 'for s in 1 2 3 4 5 6 7 8 9 10 11 12; do python3 remodel.py $s 20 || exit 1; done', 200), ('under way', 'python3 under_way.py 300 4', 100),
    ('remade lists', 'python3 remake.py', 200), ('stories', 'python3 stories.py 0 90 60 1', 400)]

def build(name):
    """The workspace with one file changed, built. The build cache is shared, so only the core is compiled again."""
    d = OUT / name; shutil.rmtree(d, ignore_errors=True)
    files = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard'], cwd=REPO, check=True, capture_output=True, text=True).stdout.split('\n')
    for f in filter(None, files):
        (d / f).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(REPO / f, d / f)
    if name != 'healthy':
        _, file, text, instead = RULES[name][:4]; p = d / 'core' / file; s = p.read_text()
        if s.count(text) != 1: sys.exit(f'{name}: the text to break is in {file} {s.count(text)} times, update broken.py')
        p.write_text(s.replace(text, instead))
    r = subprocess.run(['blood', 'build', 'bd_shop.main', '--release', '-o', str(OUT / (name + '.bin'))], cwd=d, capture_output=True, text=True)
    if r.returncode: sys.exit(f'{name} does not build\n{r.stdout[-2000:]}{r.stderr[-2000:]}')

def noticed(name, n):
    env = {**os.environ, 'N': str(n), 'SHOP': str(OUT / (name + '.bin'))}
    # A rule may name the check that is made for it, to be tried first.
    first = RULES[name][4] if name in RULES and len(RULES[name]) > 4 else ''
    for check, command, limit in sorted(CHECKS, key=lambda c: c[0] != first):
        subprocess.run(['./restart.sh', str(n)], cwd=HERE, env=env, check=True, capture_output=True)
        try:
            r = subprocess.run(['bash', '-c', command], cwd=HERE, env=env, capture_output=True, text=True, timeout=limit)
            if r.returncode: return check, (r.stdout + r.stderr).strip().split('\n')[-1]
        except subprocess.TimeoutExpired: return check, 'no answer in time'
    return None, ''

def work(todo, n, missed):
    while True:
        try: name = todo.get_nowait()
        except queue.Empty: return
        try: build(name); check, why = noticed(name, n)
        except (SystemExit, subprocess.CalledProcessError) as x: check, why = None, str(x)
        fine = (check is None and not why) if name == 'healthy' else check is not None
        if not fine: missed.append(name)
        print('ok   ' if fine else 'WRONG', name.ljust(17), (check or 'passes everything').ljust(18), why[:150], flush=True)

if __name__ == '__main__':
    os.environ.setdefault('PGHOST', '127.0.0.1'); os.environ.setdefault('PGPORT', '5432'); os.environ.setdefault('PGUSER', 'postgres')
    todo, missed = queue.Queue(), []
    for name in sys.argv[1:] or ['healthy', *RULES]: todo.put(name)
    lanes = [threading.Thread(target=work, args=(todo, n, missed)) for n in range(1, 5)]
    for t in lanes: t.start()
    for t in lanes: t.join()
    subprocess.run(['./stop.sh', '1', '2', '3', '4'], cwd=HERE)
    print('missed', missed); sys.exit(bool(missed))
