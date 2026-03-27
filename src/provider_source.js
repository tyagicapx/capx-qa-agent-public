/**
 * Capx QA Agent - Injected Ethereum Provider (Bundled Version)
 * 
 * This provider is injected into the browser page before any dApp loads.
 * It emulates MetaMask by implementing EIP-1193 and EIP-6963 interfaces.
 * All signing operations are performed inline using ethers.js (bundled).
 * 
 * Placeholders __WALLET_ADDRESS__ and __PRIVATE_KEY__ are replaced at runtime.
 */

const { Wallet, JsonRpcProvider, hashMessage, SigningKey, getBytes, keccak256, Transaction, toBeHex } = require("ethers");

(function () {
  const WALLET_ADDRESS = "__WALLET_ADDRESS__";
  const PRIVATE_KEY = "__PRIVATE_KEY__";
  const CAPX_RPC = "https://rpc.capx.ai";
  const CAPX_CHAIN_ID = 757;
  const CAPX_CHAIN_ID_HEX = "0x2f5";

  // Create ethers wallet for signing
  const wallet = new Wallet(PRIVATE_KEY);
  const rpcProvider = new JsonRpcProvider(CAPX_RPC, CAPX_CHAIN_ID);

  // Event emitter
  const listeners = {};

  function emit(event, ...args) {
    if (listeners[event]) {
      listeners[event].forEach((cb) => {
        try { cb(...args); } catch (e) { console.error("[CapxQA] Event error:", e); }
      });
    }
  }

  // RPC passthrough to Capx node
  let rpcId = 1;
  async function rpcCall(method, params = []) {
    const res = await fetch(CAPX_RPC, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: rpcId++, method, params }),
    });
    const json = await res.json();
    if (json.error) throw new Error(json.error.message || JSON.stringify(json.error));
    return json.result;
  }

  // The provider object (EIP-1193)
  const provider = {
    isMetaMask: true,
    isConnected: () => true,
    chainId: CAPX_CHAIN_ID_HEX,
    networkVersion: String(CAPX_CHAIN_ID),
    selectedAddress: WALLET_ADDRESS.toLowerCase(),
    _metamask: {
      isUnlocked: () => Promise.resolve(true),
    },

    on(event, cb) {
      if (!listeners[event]) listeners[event] = [];
      listeners[event].push(cb);
      return provider;
    },

    removeListener(event, cb) {
      if (listeners[event]) {
        listeners[event] = listeners[event].filter((l) => l !== cb);
      }
      return provider;
    },

    removeAllListeners(event) {
      if (event) delete listeners[event];
      else Object.keys(listeners).forEach((k) => delete listeners[k]);
      return provider;
    },

    async request({ method, params = [] }) {
      console.log(`[CapxQA] Provider request: ${method}`, JSON.stringify(params).substring(0, 200));

      switch (method) {
        case "eth_requestAccounts":
        case "eth_accounts":
          return [WALLET_ADDRESS.toLowerCase()];

        case "eth_chainId":
          return CAPX_CHAIN_ID_HEX;

        case "net_version":
          return String(CAPX_CHAIN_ID);

        case "wallet_switchEthereumChain": {
          const chainId = params[0]?.chainId;
          if (chainId === CAPX_CHAIN_ID_HEX || parseInt(chainId, 16) === CAPX_CHAIN_ID) {
            return null;
          }
          throw { code: 4902, message: "Chain not supported" };
        }

        case "wallet_addEthereumChain":
          return null;

        case "personal_sign": {
          console.log("[CapxQA] Auto-signing personal message");
          const message = params[0];
          // personal_sign: first param is hex message, second is address
          let msgToSign;
          if (message.startsWith("0x")) {
            // Convert hex to string
            const hex = message.slice(2);
            const bytes = [];
            for (let i = 0; i < hex.length; i += 2) {
              bytes.push(parseInt(hex.substr(i, 2), 16));
            }
            msgToSign = new TextDecoder().decode(new Uint8Array(bytes));
          } else {
            msgToSign = message;
          }
          const signature = await wallet.signMessage(msgToSign);
          console.log("[CapxQA] Signature generated:", signature.substring(0, 20) + "...");
          return signature;
        }

        case "eth_sign": {
          console.log("[CapxQA] Auto-signing eth_sign");
          const msgHash = params[1];
          const signingKey = new SigningKey(PRIVATE_KEY);
          const sig = signingKey.sign(getBytes(msgHash));
          return sig.serialized;
        }

        case "eth_signTypedData":
        case "eth_signTypedData_v3":
        case "eth_signTypedData_v4": {
          console.log("[CapxQA] Auto-signing typed data");
          const typedData = typeof params[1] === "string" ? JSON.parse(params[1]) : params[1];
          const { domain, types, message: msg, primaryType } = typedData;
          // Remove EIP712Domain from types if present
          const cleanTypes = { ...types };
          delete cleanTypes.EIP712Domain;
          const signature = await wallet.signTypedData(domain, cleanTypes, msg);
          console.log("[CapxQA] TypedData signature:", signature.substring(0, 20) + "...");
          return signature;
        }

        case "eth_sendTransaction": {
          console.log("[CapxQA] Auto-signing and sending transaction");
          const tx = params[0];
          try {
            // Get nonce
            const nonce = await rpcCall("eth_getTransactionCount", [WALLET_ADDRESS.toLowerCase(), "latest"]);
            // Get gas price
            const gasPrice = await rpcCall("eth_gasPrice", []);
            // Estimate gas if not provided
            let gas = tx.gas || tx.gasLimit;
            if (!gas) {
              try {
                gas = await rpcCall("eth_estimateGas", [tx]);
              } catch (e) {
                gas = "0x5208"; // 21000 default
              }
            }

            const txObj = {
              to: tx.to,
              from: WALLET_ADDRESS.toLowerCase(),
              nonce: parseInt(nonce, 16),
              gasLimit: gas,
              gasPrice: gasPrice,
              value: tx.value || "0x0",
              data: tx.data || "0x",
              chainId: CAPX_CHAIN_ID,
            };

            console.log("[CapxQA] Signing tx:", JSON.stringify(txObj).substring(0, 200));

            const connectedWallet = wallet.connect(rpcProvider);
            const txResponse = await connectedWallet.sendTransaction(txObj);
            console.log("[CapxQA] Transaction sent:", txResponse.hash);
            return txResponse.hash;
          } catch (e) {
            console.error("[CapxQA] Transaction error:", e.message || e);
            throw e;
          }
        }

        case "eth_getBalance":
        case "eth_getTransactionCount":
        case "eth_getTransactionReceipt":
        case "eth_getTransactionByHash":
        case "eth_blockNumber":
        case "eth_getBlockByNumber":
        case "eth_getBlockByHash":
        case "eth_call":
        case "eth_estimateGas":
        case "eth_gasPrice":
        case "eth_getCode":
        case "eth_getLogs":
        case "eth_getStorageAt":
          return await rpcCall(method, params);

        case "wallet_requestPermissions":
          return [{ parentCapability: "eth_accounts" }];

        case "wallet_getPermissions":
          return [{ parentCapability: "eth_accounts" }];

        case "eth_subscribe":
        case "eth_unsubscribe":
          return true;

        default:
          console.warn(`[CapxQA] Unhandled method: ${method}`);
          try {
            return await rpcCall(method, params);
          } catch (e) {
            throw { code: 4200, message: `Method ${method} not supported` };
          }
      }
    },

    // Legacy methods
    enable() { return provider.request({ method: "eth_requestAccounts" }); },
    send(methodOrPayload, paramsOrCallback) {
      if (typeof methodOrPayload === "string") {
        return provider.request({ method: methodOrPayload, params: paramsOrCallback || [] });
      }
      if (typeof paramsOrCallback === "function") {
        provider.request({ method: methodOrPayload.method, params: methodOrPayload.params || [] })
          .then((r) => paramsOrCallback(null, { id: methodOrPayload.id, jsonrpc: "2.0", result: r }))
          .catch((e) => paramsOrCallback(e, null));
        return;
      }
      return provider.request({ method: methodOrPayload.method, params: methodOrPayload.params || [] });
    },
    sendAsync(payload, callback) {
      provider.request({ method: payload.method, params: payload.params || [] })
        .then((r) => callback(null, { id: payload.id, jsonrpc: "2.0", result: r }))
        .catch((e) => callback(e, null));
    },
  };

  // Install as window.ethereum
  Object.defineProperty(window, "ethereum", {
    value: provider,
    writable: false,
    configurable: false,
  });

  // Announce provider
  window.dispatchEvent(new Event("ethereum#initialized"));

  // EIP-6963: Announce as MetaMask
  const info = {
    uuid: "350670db-19fa-4704-a166-e52e178e6e97",
    name: "MetaMask",
    icon: "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='32' height='32'><rect width='32' height='32' rx='8' fill='%23F6851B'/></svg>",
    rdns: "io.metamask",
  };

  const announceProvider = () => {
    window.dispatchEvent(
      new CustomEvent("eip6963:announceProvider", {
        detail: Object.freeze({ info, provider }),
      })
    );
  };

  announceProvider();
  window.addEventListener("eip6963:requestProvider", announceProvider);

  console.log("[CapxQA] Bundled wallet provider injected. Address:", WALLET_ADDRESS);
})();
