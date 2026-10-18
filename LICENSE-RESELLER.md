# BlockHost Commercial License — Reseller Edition
### (Commercial Hosting Business & Multi-Tenant Operator License)
**Version 1.0 — Effective Date: 2026**

IMPORTANT: PLEASE READ THIS LICENSE AGREEMENT CAREFULLY BEFORE DOWNLOADING, INSTALLING, OR USING THE BLOCKHOST SOFTWARE. BY DOWNLOADING, INSTALLING, COPYING, OR USING BLOCKHOST RESELLER EDITION ("SOFTWARE"), YOU ("BUYER" OR "LICENSEE") AGREE TO BE BOUND BY THE TERMS AND CONDITIONS OF THIS COMMERCIAL LICENSE.

---

### 1. GRANT OF LICENSE
Subject to the terms and one-time payment of the Reseller Edition commercial purchase price ($499+) via Lemon Squeezy, BlockHost grants Licensee a non-exclusive, non-transferable, perpetual commercial license to:
1. **Commercial Hosting Business Rights:** Install, execute, and self-host the Software to operate a commercial hosting business, container PaaS, game server hosting provider, or managed cloud platform offering services, compute, and applications to third-party paying customers.
2. **Multi-Tenant User Management:** Permit unlimited third-party customer signups, organization workspaces, and customer access isolation.
3. **Automated Commercial Billing:** Utilize the integrated multi-provider billing lifecycle (Stripe, Razorpay, Paddle) and prepaid credit wallet system (Blockcoins) to charge paying end-users for compute, storage, bandwidth, and add-on services.
4. **Cloud Auto-Provisioning:** Utilize automated cloud VPS provisioning (Contabo API, Hetzner Cloud, AWS EC2) with dynamic autoscaling pools and live customer workload migration / node evacuation.
5. **Unlimited Worker Nodes:** Connect and orchestrate an unlimited number of worker nodes (self-hosted bare metal or cloud VPS).
6. **White-Label & Rebranding:** Rebrand the web portal, domain routing, emails, and platform interface under Licensee's own company name and brand identity.
7. **Perpetual Usage:** Operate the platform perpetually without mandatory recurring software licensing fees to BlockHost.

---

### 2. STRICT PROHIBITIONS & LIMITATIONS
Licensee shall NOT, directly or indirectly:
1. **No Software Redistribution / Off-The-Shelf Resale:** Sublicense, resell, redistribute, open-source, repackage, or transfer the BlockHost source code, compiled binaries (`.so`), Docker images, or setup installer kits as a standalone software product. Licensee is licensed to sell *hosting services powered by the platform*, NOT to sell the BlockHost software code or installer archive.
2. **No License Key Sharing:** Share, leak, publish, or distribute the Lemon Squeezy license key (`BLOCKHOST_LICENSE_KEY`).
3. **No Reverse Engineering of Proprietary Modules:** Decompile, disassemble, decrypt, extract, or reverse-engineer the compiled binary modules (`edition.so`, `deployments.so`, `node_migrator.so`, `billing_lifecycle.so`, `evacuator.so`, `license_guard.so`).

---

### 3. ACTIVATION & TELEMETRY
1. **Activation Limit:** Each Reseller Edition license key permits activation on up to **five (5) concurrent self-hosted control-plane instances** (e.g., Regional Clusters, Staging, QA, Disaster Recovery, Local Dev).
2. **Hardware Fingerprint:** The Software generates a deterministic, non-reversible hardware fingerprint (`instance_name` / `instance_id`) derived from the primary control plane machine identifiers.
3. **Lemon Squeezy Validation:** License activation and periodic revalidation (with a 72-hour offline resiliency grace cache) occur via the Lemon Squeezy License API. Chargebacks or refunded purchases result in immediate license revocation.

---

### 4. INTELLECTUAL PROPERTY RIGHTS
BlockHost and its licensors retain all right, title, and interest, including all patent, copyright, trademark, trade secret, and other intellectual property rights, in and to the Software, core orchestration engines, compiled binaries, and underlying platform architecture.

---

### 5. DISCLAIMER OF WARRANTIES & LIMITATION OF LIABILITY
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES, LOSS OF DATA, OR OTHER LIABILITY ARISING FROM, OUT OF, OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
