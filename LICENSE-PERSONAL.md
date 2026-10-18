# BlockHost Commercial License — Personal Edition
### (Single-Owner, Internal & Direct Client Deployments)
**Version 1.0 — Effective Date: 2026**

IMPORTANT: PLEASE READ THIS LICENSE AGREEMENT CAREFULLY BEFORE DOWNLOADING, INSTALLING, OR USING THE BLOCKHOST SOFTWARE. BY DOWNLOADING, INSTALLING, COPYING, OR USING BLOCKHOST PERSONAL EDITION ("SOFTWARE"), YOU ("BUYER" OR "LICENSEE") AGREE TO BE BOUND BY THE TERMS AND CONDITIONS OF THIS COMMERCIAL LICENSE.

---

### 1. GRANT OF LICENSE
Subject to the terms and one-time payment of the Personal Edition commercial purchase price ($29) via Lemon Squeezy, BlockHost grants Licensee a non-exclusive, non-transferable, perpetual commercial license to:
1. **Self-Host:** Install, execute, and run the Software on private servers, cloud virtual private servers (VPS), or local workstations owned, leased, or controlled by Licensee.
2. **Own Applications & Direct Client Apps:** Host unlimited personal applications, side projects, production services, managed databases, and direct client applications/websites built or directly managed by Licensee or Licensee's agency.
3. **Custom Domains:** Bind unlimited custom domain names with automated Caddy SSL termination for own applications and direct client websites.
4. **Worker Nodes:** Connect and orchestrate up to three (3) self-hosted worker nodes (VPS or bare metal) via the agent registration system.
5. **No Recurring Fees:** Use the Software indefinitely without monthly subscription fees or software license expiration.
6. **Configuration Customization:** Modify configuration files, environment variables, deployment templates, and frontend assets for internal operational purposes.

---

### 2. STRICT PROHIBITIONS & RESELLER RESTRICTIONS
Licensee shall NOT, directly or indirectly:
1. **No Reseller / Multi-Tenant Commercial Hosting Business:** Use the Personal Edition to operate a public hosting company, multi-tenant container platform, VPS provider, or commercial hosting business for third-party paying users. Public user registration and multi-tenant billing are disabled in Personal Edition.
2. **No Software Resale or Redistribution:** Sublicense, resell, rent, lease, redistribute, publish, assign, or transfer the source code, compiled binaries (`.so`), Docker images, setup scripts, or release ZIP archives to any third party.
3. **No License Key Sharing:** Share, leak, publish, or distribute the Lemon Squeezy license key (`BLOCKHOST_LICENSE_KEY`). Each key is cryptographically assigned to Licensee's order.
4. **No Reverse Engineering of Proprietary Binaries:** Decompile, disassemble, decrypt, extract, or reverse-engineer the compiled binary modules (`edition.so`, `deployments.so`, `license_guard.so`).
5. **Node Cap Bypass:** Attempt to circumvent the three (3) worker node limit enforced in compiled binaries. Operating more than three worker nodes requires upgrading to the Reseller Edition.

---

### 3. ACTIVATION & TELEMETRY
1. **Activation Limit:** Each Personal Edition license key permits activation on up to **three (3) concurrent self-hosted server instances** (e.g., Production, Staging, and Local Development).
2. **Hardware Fingerprint:** The Software generates a deterministic, non-reversible hardware fingerprint (`instance_name` / `instance_id`) derived from the server's machine identifiers.
3. **Lemon Squeezy Validation:** License activation and periodic revalidation (with a 72-hour offline resiliency grace cache) occur via the Lemon Squeezy License API. Chargebacks, refunds, or leaked keys result in immediate license revocation.

---

### 4. INTELLECTUAL PROPERTY RIGHTS
BlockHost and its licensors retain all right, title, and interest, including all patent, copyright, trademark, trade secret, and other intellectual property rights, in and to the Software, compiled binaries, orchestrator engines, and documentation.

---

### 5. DISCLAIMER OF WARRANTIES & LIMITATION OF LIABILITY
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES, LOSS OF DATA, OR OTHER LIABILITY ARISING FROM, OUT OF, OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
