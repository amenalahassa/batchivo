# Tasks: Operator comments and the model's vocabulary (015)

- [x] T001 Migration `preflight_review_comments_v1` (anchor `code`, `sketch_entry_id` FK cascade) + model; migration test
- [x] T002 Schemas: AnchorIn code/sketch targets and point rules; AnchorResponse; SketchResponse; FeedbackEvent.item_anchors; ModelVocabulary
- [x] T003 Service: anchor resolution (code → part, code on part, sketch of the idea), sketches in detail, feedback anchors, vocabulary
- [x] T004 Routes: vocabulary + token policy; API tests (notes by target, 422s, sketch isolation, feedback, vocabulary 200/404/401/403)
- [x] T005 MCP `get_model_vocabulary`; feedback anchors; items with code/sketch; tests
- [x] T006 Frontend types + API (`addNote` anchors, `vocabulary`), `placeLabelFor` for code/sketch/global
- [x] T007 `NoteComposer`; Model tab comment mode (3D pick, code, global); plate comments
- [x] T008 `SketchView` (Croquis tab): images, click to pin, pins, composer
- [x] T009 `ModelVocabulary`: review tab + ModelDetailPage section
- [x] T010 Vitest for T006–T009; gates (pytest, ruff, vitest, eslint, tsc)
- [x] T011 Walkthrough on seeded data (Edge); docs; agent read-back of feedback
