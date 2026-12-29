# How the agents work

```mermaid
flowchart TD
    Q[User question] --> L[Lead agent<br/>2-3 answers or findings to test<br/>+ list of topics it left out]
    L --> U[You check the plan<br/>edit it or swap in a left-out topic, then approve<br/>nothing more is spent until you do]
    U -->|LangGraph Send, one per answer or finding| R[Research agents<br/>find the best evidence for each one]
    R --> J[Judge<br/>gives each one a verdict<br/>better sources count more]
    J --> D{Is evidence missing?<br/>asked only once}
    D -->|yes, the judge could not decide| X[Extra search<br/>looks only for what is missing]
    X --> J2[Judge again<br/>weighs all the evidence]
    D -->|no, or a limit is reached| W[Writer<br/>uses only the judged evidence]
    J2 --> W
    W --> S[Sentence check<br/>removes what the evidence does not support]
    S --> OUT[Conclusion + confidence level<br/>+ both sides + what would change it<br/>+ topics not covered]
```
