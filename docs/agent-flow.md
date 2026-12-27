# How the agents work

```mermaid
flowchart TD
    Q[User question] --> L[Lead agent<br/>2-3 answers or findings to test<br/>+ list of topics it left out]
    L --> U[You check the plan<br/>edit it or swap in a left-out topic, then approve<br/>nothing more is spent until you do]
    U -->|LangGraph Send, one per answer or finding| R[Research agents<br/>find the best evidence FOR each one]
    R --> K[Skeptic agents<br/>search for proof each one is WRONG]
    K --> J[Judge<br/>weighs both sides<br/>better sources count more]
    J --> D{Sure enough?}
    D -->|no, only 1 extra round| X[Extra search<br/>looks only for what the judge is missing]
    X --> J
    D -->|yes, or a limit is reached| W[Writer<br/>uses only the judged evidence]
    W --> S[Sentence check<br/>removes what the evidence does not support]
    S --> OUT[Conclusion + confidence level<br/>+ both sides + what would change it<br/>+ topics not covered]
```
