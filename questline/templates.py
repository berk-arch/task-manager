"""Ready-made questlines, inserted as a new chapter ("+ Chapter" -> From template).

How a template is written (keep new ones in this style, so every questline reads the same):
  * Title  = verb + object, short enough for the card ("Create GD&T drawings").
  * Notes  = "Goal:" one line, "Done when:" a checkable finish line, optional "Tip:".
  * Tasks  = the concrete steps (the checklist in the panel).
  * Layout = main chain left -> right on one row; branches that run in parallel
             above it; optional side quests below the quest they belong to.
  * Dates  = days from today (due_in), so a fresh copy always starts on time.

Position: col/row in grid units. COL_W/ROW_H convert to map coordinates.
"""

COL_W = 190         # NODE_W 150 + 40 gap (same spacing as "Add next quest")
ROW_H = 120         # main row 0; parallel branches row -1; side quests use "side" (below parent)
SIDE_DY = 100       # side quest sits this far below its parent (same as "Add side quest")


def note(goal, done_when, tip=""):
    text = "Goal: %s\nDone when: %s" % (goal, done_when)
    return text + ("\nTip: %s" % tip if tip else "")


ENGINEERING = {
    "name": "Engineering design project",
    "description": "Kick-off to production release: requirements, 3D, analysis, GD&T drawings, "
                   "review. A worked example - rename and adapt the quests to your project.",
    "quests": [
        {"key": "kick", "title": "Kick-off: define scope", "col": 0, "row": 0,
         "category": "Management", "importance": 2, "due_in": 1,
         "desc": note("Everyone agrees what will be delivered, by when, and by whom.",
                      "Scope, deliverables and deadline are written down and confirmed.",
                      "This questline is a template: rename quests, delete what you don't need, "
                      "right-click a line to insert a step."),
         "tasks": ["Collect customer / internal requirements", "Agree deliverables and deadline",
                   "List stakeholders and reviewers"]},
        {"key": "req", "title": "Write requirements list", "col": 1, "row": 0, "deps": ["kick"],
         "category": "Document preparation", "due_in": 3,
         "desc": note("A numbered, testable list of what the design must meet.",
                      "Requirements document is shared and has no open questions."),
         "tasks": ["Functional requirements", "Interfaces and envelope dimensions",
                   "Material, standards and environmental conditions"]},
        {"key": "quote", "title": "Request material quote", "col": 2.5, "row": -1, "deps": ["req"],
         "category": "Purchasing / supplier", "due_in": 6, "waiting_on": "Supplier",
         "desc": note("Price and lead time are known before the detail design is fixed.",
                      "Written quote received and attached to the project folder.",
                      "Runs in parallel with the concept work. The blue clock means "
                      "you are waiting on someone else - clear it when the answer arrives."),
         "tasks": ["Send RFQ with drawings / specs", "Follow up on lead time"]},
        {"key": "concept", "title": "Build concept 3D model", "col": 2, "row": 0, "deps": ["req"],
         "category": "3D design", "due_in": 7,
         "desc": note("A first model that shows the layout and main dimensions.",
                      "Concept model reviewed informally; main dimensions frozen."),
         "tasks": ["Skeleton / layout sketch", "Main parts modelled", "Quick fit check with interfaces"]},
        {"key": "alt", "title": "Explore an alternative concept", "side_of": "concept",
         "category": "3D design", "importance": 0,
         "desc": note("Check whether a simpler or cheaper layout exists.",
                      "Pros/cons noted - optional, never blocks the main line.")},
        {"key": "calc", "title": "Run strength & tolerance analysis", "col": 3, "row": 0,
         "deps": ["concept"], "category": "Analysis", "importance": 2, "due_in": 10,
         "desc": note("Prove the design is strong enough and the parts fit together.",
                      "Safety factors and tolerance stack-up documented and above limits."),
         "tasks": ["Load cases defined", "FEA / hand calculation", "Tolerance stack-up of critical chain"]},
        {"key": "detail", "title": "Finish detail 3D design", "col": 4, "row": 0,
         "deps": ["calc", "quote"], "category": "3D design", "due_in": 12,
         "desc": note("Production-ready models with final materials and features.",
                      "All parts complete, interference check is clean.",
                      "Needs both the analysis and the supplier quote - see the two arrows in."),
         "tasks": ["Final features, fillets, chamfers", "Materials and mass properties", "Interference check"]},
        {"key": "dwg", "title": "Create GD&T drawings", "col": 5, "row": 0, "deps": ["detail"],
         "category": "GD&T drawing", "importance": 2, "due_in": 14,
         "desc": note("Drawings that fully and unambiguously define every part.",
                      "Every part has a checked drawing with datums and tolerances."),
         "tasks": ["Datum scheme", "Geometric tolerances on functional features",
                   "Title block, revision, material, notes"]},
        {"key": "std", "title": "Check drawings against company standard", "side_of": "dwg",
         "category": "GD&T drawing",
         "desc": note("Catch format issues before the formal review.",
                      "Checklist passed - optional but saves review time.")},
        {"key": "review", "title": "Hold design review", "col": 6, "row": 0, "deps": ["dwg"],
         "category": "Meeting / communication", "due_in": 16,
         "desc": note("Reviewers approve the design or list required changes.",
                      "Review minutes saved; all actions closed or scheduled."),
         "tasks": ["Send review package 2 days before", "Hold meeting and take minutes",
                   "Close review actions"]},
        {"key": "release", "title": "Release for production", "col": 7, "row": 0, "deps": ["review"],
         "category": "Production design", "importance": 3, "due_in": 18,
         "desc": note("Production can start with the approved data set.",
                      "Drawings and models released in PDM; production notified."),
         "tasks": ["Release in PDM / document system", "Hand over to production", "Inform stakeholders"]},
        {"key": "lessons", "title": "Write lessons learned", "side_of": "release",
         "category": "Document preparation", "importance": 0,
         "desc": note("Make the next project easier.",
                      "Three things to keep and three to change are written down.")},
    ],
}

SKELETON = {
    "name": "Project skeleton",
    "description": "A blank five-step structure (goal, plan, work, review, deliver) "
                   "to rename and fill in for any task or project.",
    "quests": [
        {"key": "goal", "title": "Define the goal", "col": 0, "row": 0, "importance": 2, "due_in": 1,
         "desc": note("Write one sentence that says what 'finished' looks like.",
                      "The goal and the deadline are clear.",
                      "Rename each quest to fit your work: click it, then edit the title on the right."),
         "tasks": ["Who needs it?", "What exactly is delivered?", "By when?"]},
        {"key": "plan", "title": "Plan the steps", "col": 1, "row": 0, "deps": ["goal"], "due_in": 3,
         "desc": note("Break the work into steps you can finish in a day or less.",
                      "Each step is a quest on this map.",
                      "Right-click a quest -> Add next quest, or right-click a line -> Insert quest here.")},
        {"key": "work", "title": "Do the work", "col": 2, "row": 0, "deps": ["plan"], "due_in": 7,
         "desc": note("Complete the planned steps.",
                      "All tasks below are ticked."),
         "tasks": ["Step 1", "Step 2", "Step 3"]},
        {"key": "extra", "title": "Nice-to-have extra", "side_of": "work", "importance": 0,
         "desc": note("Optional improvement if time allows.",
                      "Done or consciously skipped - side quests never block the main line.")},
        {"key": "check", "title": "Review and fix", "col": 3, "row": 0, "deps": ["work"], "due_in": 9,
         "desc": note("Check the result against the goal and fix what is missing.",
                      "Result meets the goal; no open issues.")},
        {"key": "deliver", "title": "Deliver and close", "col": 4, "row": 0, "deps": ["check"],
         "importance": 2, "due_in": 10,
         "desc": note("Hand the result over and tell the people involved.",
                      "Delivered, confirmed, and archived.")},
    ],
}

TEMPLATES = [ENGINEERING, SKELETON]
