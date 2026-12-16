# Booking Flow - Complete Diagram

## High-Level Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                     CALL INITIATED                                   │
│                (Customer calls Apollo Healthcare)                    │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│              receptionist_flow.process_customer_response()          │
│  ✓ Receive transcribed customer text                                │
│  ✓ Add to conversation history                                      │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
                    ┌─────────────────────┐
                    │ Detect Booking      │
                    │ Intent?             │
                    └────────┬────────────┘
                             │
                 ┌───────────┴───────────┐
                 │                       │
              NO │                    YES │
                 ▼                       ▼
         [General Chat]    [Initialize Booking Workflow]
                 │          booking_workflow_orchestrator
                 │          .initialize_booking_session()
                 │                       │
                 │                       ▼
                 │          ┌──────────────────────────────┐
                 │          │ Create BookingStateManager   │
                 │          │ with BookingState            │
                 │          │ Phase = SERVICE_SELECTION   │
                 │          └────────┬─────────────────────┘
                 │                   │
                 │                   ▼
                 │    ┌─────────────────────────────────────┐
                 │    │ Call process_caller_response()      │
                 │    │ with manager + response_text        │
                 │    └────────┬────────────────────────────┘
                 │             │
                 │             ▼
                 │    ┌─────────────────────────────────────┐
                 │    │ 1. Get next_field_to_collect()      │
                 │    │    from BookingStateManager         │
                 │    │    Returns: "selected_service"      │
                 │    └────────┬────────────────────────────┘
                 │             │
                 │             ▼
                 │    ┌─────────────────────────────────────┐
                 │    │ 2. Extract field value using        │
                 │    │    BookingContextManager            │
                 │    │    .extract_field_from_response()   │
                 │    │                                      │
                 │    │ For selected_service:               │
                 │    │ - Clean punctuation: "थायराइड।" →  │
                 │    │   "थायराइड"                        │
                 │    │ - Match via alias                   │
                 │    │ - Return ServiceMatch or None       │
                 │    └────────┬────────────────────────────┘
                 │             │
                 │             ▼
                 │    ┌─────────────────────────────────────┐
                 │    │ Check field_value                   │
                 │    └────────┬────────────────────────────┘
                 │             │
                 │   ┌─────────┴─────────┐
                 │   │                   │
              None │                    │ ServiceMatch object
                 │   ▼                   ▼
                 │   │   ┌─────────────────────────┐
                 │   │   │ 3. Validate field       │
                 │   │   │    using BookingContext │
                 │   │   │    Manager.validate_    │
                 │   │   │    field_value()        │
                 │   │   └────────┬────────────────┘
                 │   │            │
                 │   │            ▼
                 │   │  ┌─────────────────────┐
                 │   │  │ Valid?              │
                 │   │  └────────┬────────────┘
                 │   │           │
                 │   │    ┌──────┴──────┐
                 │   │    │             │
                 │   │   NO │          YES │
                 │   │    ▼             ▼
                 │   │  Error    ┌──────────────────────┐
                 │   │  Return   │ 4. collect_response()│
                 │   │  error    │    - Store in state  │
                 │   │  context  │    - Update property │
                 │   │           │    - Increment turn  │
                 │   │           └──────┬───────────────┘
                 │   │                  │
                 │   │                  ▼
                 │   │           ┌──────────────────────┐
                 │   │           │ 5. persist_to_redis()│
                 │   │           │    - Save state      │
                 │   │           │    - TTL 1 hour      │
                 │   │           └──────┬───────────────┘
                 │   │                  │
                 │   │                  ▼
                 │   │           ┌──────────────────────┐
                 │   │           │ 6. advance_phase()   │
                 │   │           │    - For service:    │
                 │   │           │      new patient →   │
                 │   │           │      PATIENT_        │
                 │   │           │      DETAILS         │
                 │   │           │      existing →      │
                 │   │           │      DATE_SELECT     │
                 │   │           └──────┬───────────────┘
                 │   │                  │
                 │   │                  ▼
                 │   │           ┌──────────────────────┐
                 │   │           │ return (True,        │
                 │   │           │         "field",     │
                 │   │           │         value_dict)  │
                 │   │           └──────┬───────────────┘
                 │   │                  │
         ┌───────┴───┴──────────────────┴──────────────┐
         │                                              │
         ▼                                              ▼
    [Error Case]                              [Success Case]
         │                                              │
         ▼                                              ▼
    receptionist_flow                      receptionist_flow
    checks:                                checks:
    - success = False                      - success = True
         │                                              │
         ▼                                              ▼
    if needs_                               Get next
    suggestions:                            question from
    Show options                            manager
         │                                              │
         ├──────────────────┬──────────────────────┤
         │                  │                      │
         ▼                  ▼                      ▼
    [Offer Services] [Same Q Again]      [New Question]
         │                  │                      │
         └──────────────────┴──────────────────────┘
                             │
                             ▼
                  ┌─────────────────────────┐
                  │ Check phase             │
                  └────────┬────────────────┘
                           │
                     ┌─────┴─────┐
                     │           │
              CONFIRMATION   Other
              Phase?         Phase?
                     │           │
                     ▼           ▼
            [Persist Booking]  [Ask Next]
                     │           │
                     ▼           ▼
            ┌──────────────────┐ │
            │ Atomic Txn:      │ │
            │ 1. Create Patient│ │
            │ 2. Create Booking│ │  
            │ 3. Create Items  │ │  
            │ 4. Update Slots  │ │  
            │ 5. Update Logs   │ │  
            └────────┬─────────┘ │  
                     │           │  
                     ▼           ▼  
            [Success]      [Synthesize &
            Generate        Send Question
            Confirmation]   TTS]
                     │           │
                     ▼           ▼
            [Play Response] [Wait for
             via TTS]       next turn]
                     │           │
                     ▼           ▼
            [End Call]      [Loop back]
```

## State Machine - Field Collection Order

```
START
  │
  ▼
┌──────────────────┐
│ BOOKING INITIATED│
│ Ask: "Which test"│
└────────┬─────────┘
         │
         ▼
    ┌───────────────────────────────────┐
    │ selected_service collected?       │
    │ ✓ Extracted & validated           │
    │ ✓ Stored in state                 │
    │ ✓ Persisted to Redis              │
    └────────┬────────────────────────┘
             │
             ├─→ is_new_patient?
             │        │
             │    ┌───┴───┐
             │    │       │
             │   YES     NO
             │    │       │
             │    ▼       │
             │  ┌─────┐  │
             │  │patient_name│  │
             │  │...     │  │
             │  │patient_gender│ │
             │  │       ├──┘
             │  └─────┘
             │    │
             └────┴──→ ┌────────────┐
                      │preferred_date
                      │   (Ask: "What date?")
                      │   ✓ Validate slots exist
                      └────────┬───────────┘
                               │
                               ▼
                      ┌────────────────┐
                      │preferred_time  │
                      │ ✓ Validate in  │
                      │   available    │
                      │   slots        │
                      └────────┬───────┘
                               │
                               ▼
                      ┌────────────────┐
                      │collection_mode │
                      │ home or center?│
                      └────────┬───────┘
                               │
                        ┌──────┴──────┐
                        │             │
                      HOME        CENTER
                        │             │
                        ▼             ▼
                   ┌─────────┐    [Ready for
                   │address  │     confirmation]
                   │pin      │
                   └────┬────┘
                        │
                        ▼
                 ┌──────────────────┐
                 │  CONFIRMATION    │
                 │  Phase Reached   │
                 │  All fields ✓    │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │ Atomic Database  │
                 │ Transaction:     │
                 │ - Create Patient │
                 │ - Create Booking │
                 │ - Create Items   │
                 │ - Reserve Slot   │
                 │ - Log Event      │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │ BOOKING COMPLETE │
                 │ Play Confirmation│
                 │ End Call         │
                 └──────────────────┘
```

## Error Handling Flow

```
Field Extraction
       │
       ▼
┌─────────────────────┐
│ extract_field_      │
│ from_response()     │
└──────────┬──────────┘
           │
      ┌────┴────┐
      │         │
    None     Value
      │         │
      ▼         ▼
   [Null]  [Validate]
      │         │
      ▼         ▼
   Check   ┌─────────┐
   if      │ Valid?  │
   service │         │
   field   └────┬────┘
      │         │
      ├─Yes     ├─No
      │         │
      ▼         ▼
 Check    Return
 booking  error
 intent   with
      │   context
      ├─Yes │
      │     └────┐
      │          ▼
      ├─No   receptionist_
      │      flow gets
      ▼      error_data
   Return
   needs_   if error_data:
   suggesti  - Show reason
   ons       - Ask again
   flag      - Log attempt
      │
      ▼
  receptionist_
  flow handles
  error
```

## State Persistence to Redis

```
After Each Successful Field Collection:

┌─────────────────────────────────────┐
│ collect_response(field, value, ...)│
│ - Update state dict                 │
│ - Update state properties           │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ persist_to_redis()                  │
│                                     │
│ 1. Convert state to dict            │
│ 2. Create Redis key:                │
│    "booking:{call_id}"              │
│ 3. Store with TTL (1 hour)         │
│ 4. Return success/failure           │
└──────────────┬──────────────────────┘
               │
               ▼
         ┌──────────────────┐
         │ Redis Key Set    │
         │ "booking:        │
         │  1797421665..."  │
         │                  │
         │ Contains:        │
         │ - call_id        │
         │ - phase          │
         │ - collected_     │
         │   details        │
         │ - patient_name   │
         │ - service_id     │
         │ - date/time      │
         │ - mode/address   │
         │ - turn_number    │
         │ - language       │
         │ - tenant_id      │
         │                  │
         │ Expires in 1h    │
         └──────────────────┘

If Call Reconnects:
  │
  ▼
Retrieve "booking:{call_id}"
  │
  ▼
Restore BookingState from dict
  │
  ▼
Resume from last collected field
```

## Complete Turn Flow

```
TURN N:

Customer speaks
      │
      ▼
     STT
   (transcribe)
      │
      ▼
  Response text
      │
      ▼
  receptionist_flow.
  process_customer_
  response(text)
      │
      ▼
   Log turn #
   Log input text
      │
      ▼
  Check booking
  workflow active
      │
      ▼
  process_caller_
  response()
      │
      ├─────────────────┐
      │                 │
   Success=False    Success=True
      │                 │
      ▼                 ▼
  Check field       get_next_
  error_data        question()
      │                 │
      ├─needs_          ├─Returns:
      │suggestions      │ - field_name
      │                 │ - prompt
      ├─Error           │ - language
      │text             │
      │                 ▼
      │             Render prompt
      └────┬─────────────────────┘
           │
           ▼
     Synthesize TTS
           │
           ▼
     Play audio
     (gated input)
           │
           ▼
     Persist to
     conversation
     history
           │
           ▼
     Log response
           │
           ▼
     Return to caller
           │
           ▼
     Wait for TURN N+1
```

---

**Visual Flowchart**: Complete Booking Workflow  
**Last Updated**: December 16, 2026  
**Status**: ✅ Current Implementation
