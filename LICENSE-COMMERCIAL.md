# BlockHost Commercial Source & Binary License
### (Personal & Agency Internal Use Only)
**Version 1.0 — Effective Date: 2026**

IMPORTANT: PLEASE READ THIS LICENSE AGREEMENT CAREFULLY BEFORE DOWNLOADING, INSTALLING, OR USING THE BLOCKHOST SOFTWARE. BY DOWNLOADING, INSTALLING, COPYING, OR USING BLOCKHOST ("SOFTWARE"), YOU ("BUYER" OR "LICENSEE") AGREE TO BE BOUND BY THE TERMS AND CONDITIONS OF THIS COMMERCIAL LICENSE.

---

### 1. GRANT OF LICENSE
Subject to the terms and payment of the applicable commercial purchase price via Lemon Squeezy, BlockHost grants the Licensee a non-exclusive, non-transferable, perpetual commercial license to:
1. Install, execute, and self-host the Software on private servers, cloud virtual private servers (VPS), or local workstations owned, leased, or controlled by the Licensee.
2. Host unlimited personal applications, side projects, production services, and managed databases.
3. Host unlimited direct client applications and websites built or managed by Licensee or Licensee's agency.
4. Modify configuration, environment variables, frontend templates, and deployment recipes for internal operational purposes.

---

### 2. STRICT PROHIBITIONS & RESTRICTIONS
Licensee shall NOT, directly or indirectly:
1. **No Resale or Redistribution:** Sublicense, resell, rent, lease, redistribute, assign, publish, transfer, or share the source code, compiled binaries (`.so`), Docker images, setup scripts, or documentation to any third party.
2. **No Competing Cloud Hosting / PaaS Service:** Use the Software, APIs, orchestrator, or architecture to operate a public commercial hosting service, PaaS, public server reseller, or cloud platform that competes directly or indirectly with BlockHost.
3. **No License Key Sharing:** Share, leak, publish, or distribute the Lemon Squeezy license key (`BLOCKHOST_LICENSE_KEY`). Each license key is cryptographically assigned to the Licensee's Lemon Squeezy Order ID.
4. **No Reverse Engineering of Proprietary Binaries:** Decompile, disassemble, decrypt, extract, or reverse-engineer the compiled Cython binary modules (`deployments.so`, `node_migrator.so`, `billing_lifecycle.so`, `evacuator.so`, `license_guard.so`).

---

### 3. ACTIVATION, HARDWARE FINGERPRINTING & AUDITING
1. **Activation Limit:** Each commercial license key permits activation on up to **3 concurrent self-hosted server instances** (e.g., Production, Staging, and Local Development).
2. **Hardware Fingerprint:** Upon startup, the Software computes a deterministic, non-reversible hardware and machine fingerprint (`instance_name` / `instance_id`) derived from the hostname and machine identifiers.
3. **Lemon Squeezy Telemetry:** Activations and periodic validations (with a 72-hour offline resiliency grace window) are verified against the Lemon Squeezy License Verification API. Fraudulent, shared, leaked, or charged-back license keys will be revoked automatically.

---

### 4. INTELLECTUAL PROPERTY RIGHTS
BlockHost and its licensors retain all right, title, and interest, including all patent, copyright, trademark, trade secret, and other intellectual property rights, in and to the Software, compiled binaries, orchestrator engines, and documentation. No title to the intellectual property in the Software is transferred to the Licensee.

---

### 5. DISCLAIMER OF WARRANTIES & LIMITATION OF LIABILITY
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES, LOSS OF DATA, OR OTHER LIABILITY ARISING FROM, OUT OF, OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
