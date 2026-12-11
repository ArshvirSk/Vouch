/**
 * Deploys VouchReputation.sol and VouchAnchor.sol and records the addresses.
 *
 * Usage:
 *   Local smoke test:   npx hardhat run scripts/deploy.cjs
 *   Polygon Amoy:       npx hardhat run scripts/deploy.cjs --network polygonAmoy
 *
 * Requires (in contracts/.env — see .env.example):
 *   PRIVATE_KEY           funded deployer key (TESTNET ONLY)
 *   POLYGON_AMOY_RPC_URL  optional RPC override
 *   POLYGONSCAN_API_KEY   optional, enables source verification after deploy
 */
const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function deployOne(name) {
  const Factory = await hre.ethers.getContractFactory(name);
  const contract = await Factory.deploy();
  await contract.waitForDeployment();
  const address = await contract.getAddress();
  const tx = contract.deploymentTransaction();
  console.log(`✅ ${name} deployed to: ${address}`);
  if (tx) console.log(`   Deploy tx:   ${tx.hash}`);
  return { address, txHash: tx ? tx.hash : null };
}

async function verify(address) {
  try {
    await hre.run("verify:verify", { address, constructorArguments: [] });
    console.log(`✅ ${address} verified on Polygonscan`);
  } catch (e) {
    console.warn(`⚠️  Verification skipped/failed for ${address}: ${e.message.split("\n")[0]}`);
  }
}

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  const network = hre.network.name;
  const balance = await hre.ethers.provider.getBalance(deployer.address);
  const chainId = Number((await hre.ethers.provider.getNetwork()).chainId);

  console.log(`Network:   ${network} (chainId ${chainId})`);
  console.log(`Deployer:  ${deployer.address}`);
  console.log(`Balance:   ${hre.ethers.formatEther(balance)} POL`);
  console.log("");

  if (network !== "hardhat" && network !== "localhost" && balance === 0n) {
    throw new Error(
      "Deployer has no funds. Get testnet POL from https://faucet.polygon.technology/ and retry."
    );
  }

  const reputation = await deployOne("VouchReputation");
  const anchor = await deployOne("VouchAnchor");

  // ── Record the deployment ──────────────────────────────
  const record = {
    network,
    chainId,
    deployer: deployer.address,
    deployedAt: new Date().toISOString(),
    contracts: {
      VouchReputation: reputation.address,
      VouchAnchor: anchor.address,
    },
    transactions: {
      VouchReputation: reputation.txHash,
      VouchAnchor: anchor.txHash,
    },
  };
  const dir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, `${network}.json`);
  fs.writeFileSync(file, JSON.stringify(record, null, 2));
  console.log(`\n   Recorded:    ${file}`);

  // ── Optional source verification ───────────────────────
  if (process.env.POLYGONSCAN_API_KEY && network !== "hardhat" && network !== "localhost") {
    console.log("\nVerifying sources on Polygonscan...");
    await verify(reputation.address);
    await verify(anchor.address);
  }

  // ── Next steps for the operator ────────────────────────
  console.log("\nNext steps:");
  console.log("  1. Add to backend/.env:");
  console.log(`       REPUTATION_CONTRACT_ADDRESS=${reputation.address}`);
  console.log(`       ANCHOR_CONTRACT_ADDRESS=${anchor.address}`);
  console.log("       PRIVATE_KEY=<the SAME funded key that deployed these contracts>");
  console.log("     (the backend signer must equal the contract owner to anchor/attest)");
  console.log("  2. Put the addresses in the frontend environment and redeploy the API.");
  console.log("  3. Restart the backend — POST /admin/run-phase3-jobs and the hourly");
  console.log("     anchoring job now go on-chain.");
  console.log(`  4. Sanity check: npx hardhat verify --network ${network} <address>`);
}

main().catch((e) => {
  console.error("Deployment failed:", e?.message ?? e);
  process.exit(1);
});
