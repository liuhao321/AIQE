from app.main import app
import sys
sys.stdout.reconfigure(encoding="utf-8")

for r in app.routes:
    if type(r).__name__ == "_IncludedRouter":
        cands = r.effective_candidates
        if cands:
            inner = cands[0]
            print(f"First candidate type: {type(inner).__name__}")
            # inner might be a tuple/list; try iterate
            for x in (inner if isinstance(inner, (list, tuple)) else [inner]):
                if hasattr(x, "routes"):
                    print(f"  has routes: {len(list(x.routes))}")
                    for r2 in x.routes:
                        ms = sorted((getattr(r2, "methods", None) or set()) - {"HEAD"})
                        if "automation" in r2.path.lower():
                            print(f"  HIT: {ms} {r2.path}")
                # Try (path, route) tuple
                if isinstance(x, tuple):
                    print(f"    tuple: {[type(z).__name__ for z in x]}")
                    for z in x:
                        if hasattr(z, "routes"):
                            print(f"      z routes: {len(list(z.routes))}")
                            for r2 in z.routes:
                                ms = sorted((getattr(r2, "methods", None) or set()) - {"HEAD"})
                                if "automation" in r2.path.lower():
                                    print(f"        HIT: {ms} {r2.path}")
