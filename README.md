# Would you move the invoice traffic too?

At a Kuala Lumpur branch, voice quality drops while invoices still load. Both applications use the same circuit. This SD-WAN exercise replays the decision to move voice to the second carrier and leave finance traffic where it is.

[Telemetry](telemetry.csv) · [Steering logic](replay.py) · [Tests](test_replay.py) · [Automated checks](https://github.com/minder1986/sdwan-multicloud-connectivity/actions)

## Replay the incident

Use Python 3.10+ in the project directory. On Windows use `py -3`. The replay needs no packages, cloud accounts or network access.

```sh
python3 replay.py
python3 replay.py --json
python3 -m unittest -v
```

Nineteen one-second samples drive 38 application decisions. The compact output omits stable intervals. The JSON report keeps every decision.

| Trace | Incident | Decision on the trace clock |
| --- | --- | --- |
| Kuala Lumpur to AWS | Jitter reaches 26 ms and loss reaches 3% at second 1 | Voice moves to B at second 2, then returns to A at second 6. Invoices stay on A throughout |
| Singapore to Azure | Path A loses the destination route while the tunnel stays up | Both switch to B at second 1. Three good samples bring them back at second 5 |
| Sydney to AWS | A loses its tunnel. B then loses its route | Both move to B at second 1. Second 2 has no path. A is usable again at second 3 |

**How fast was recovery?** In Kuala Lumpur the decision came one sample interval after the first observed degradation. In Sydney, one interval separated the no-path observation and the next usable path. The CSV supplies the clock. No live packets, routing sessions or cloud resources were involved. Actual service recovery requires a successful application transaction.

## Proposed connectivity

```mermaid
flowchart TD
    S["Singapore · Kuala Lumpur · Sydney"] --> E["Branch SD-WAN edge"]
    E --> A["Internet A"]
    E --> B["Internet B"]
    A -->|IPsec| X["AWS VPN attachments"]
    B -->|IPsec| X
    A -->|IPsec| Y["Azure VPN Gateway"]
    B -->|IPsec| Y
    X --> P["AWS service subnet"]
    Y --> Q["Azure service subnet"]
```

This is a logical design for branch service workloads. Each carrier has a private overlay to each cloud in the design. In a deployment, track every provider tunnel separately and verify return routing. The replay collapses them into one tunnel flag and one expected-prefix flag per carrier and cloud.

| Routing decision | Design assumption | Why it matters |
| --- | --- | --- |
| Branch addressing | Singapore `10.11.0.0/16`, Kuala Lumpur `10.12.0.0/16`, Sydney `10.13.0.0/16` | Give each site a distinct summary. Advertise only the approved local prefixes |
| Cloud addressing | AWS `10.40.0.0/16`, Azure `10.50.0.0/16` | Filter expected prefixes per peer. Do not use branches for cloud-to-cloud transit |
| IPsec and BGP | Track each overlay and the route learned for the application's destination | A responsive tunnel does not prove the required route exists |
| Application steering | Pick a usable path after routing checks | A fast probe cannot restore an absent route |

## Steering policy

| Application | Max round-trip delay | Max jitter | Max loss |
| --- | ---: | ---: | ---: |
| Voice | 150 ms | 20 ms | 1% |
| Invoice | 180 ms | 40 ms | 5% |

These are lab assumptions. Sample each site and destination independently.

- A lost tunnel, withdrawn route or 100% loss removes the active path immediately. Use a healthy alternative or report `NO_PATH`.
- Two consecutive quality misses trigger a switch if the alternative meets that application's limits. Keep a reachable degraded path if neither path meets the limits.
- Prefer A again after three consecutive good samples when B is healthy. A hard failure on B overrides this waiting period. With no active path, recover on the first healthy path.

**Try a counterexample.** Copy [telemetry.csv](telemetry.csv) to `experiment.csv`. For Kuala Lumpur at second 2, set `a_jitter` to 8 and `a_loss` to 0. Run `python3 replay.py --csv experiment.csv`. The single good interval separates two poor samples, so voice stays on A.

## Field troubleshooting

If failover appears successful but the invoice app stalls, check the return route and stateful inspection path. Compare application success timestamps with route changes, tunnel state and per-path loss. If both carriers drop together, verify physical diversity. For the rollout criteria, see the [SASE cutover plan](https://github.com/minder1986/enterprise-sase-architecture/blob/main/cutover.md).

[Amazon VPN tunnel options](https://docs.aws.amazon.com/vpn/latest/s2svpn/VPNTunnels.html) · [Azure VPN Gateway BGP overview](https://learn.microsoft.com/en-us/azure/vpn-gateway/vpn-gateway-bgp-overview)

---

[Chris MINDER](https://github.com/minder1986) · Personal lab built with AI assistance. All telemetry and site details are fictional.
