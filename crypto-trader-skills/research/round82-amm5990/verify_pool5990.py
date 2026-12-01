"""Verify the published registry lookup for the isolated preconfigured AMM pool."""
from pathlib import Path

import replay5990 as replay

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "gateway_http_client.py": "cd16faf8b48ea8444e8ad92e7f897c45fe5e6472be3c22ea4c27808c0e4f4fd5",
    "gw-pool-routes-v217.ts": "a5c7651e568755c808322f55fb3f57469248333ceacb975f012da8950dfc7101",
    "gw-trading-common-v217.ts": "091e30b771cb9da9cb811ff93b2b693353c65197953ad67003d4e767e00ee4b4",
    "gw-pool-service-v217.ts": "bd58b7ff6518b9d0e5df1ca89c4dc19ae3a3b1463a468e00db66810dfcc4a504",
    "gw-mainnet-pools-v217.json": "b72225e9cbb802f5b9543a9e46fb4c817130e9cfcc62bf49f69a2d51833c276f",
}


def verify_pool():
    sources = {}
    for path, checksum in EXPECTED.items():
        assert replay.hash(ROOT / path) == checksum, path
        sources[path] = (ROOT / path).read_text(encoding="utf-8")
    pinned_route = sources["gateway_http_client.py"]
    assert 'network_connector = f"{chain_name}-{network}"' in pinned_route
    assert 'f"trading/{trading_type}/execute-swap"' in pinned_route
    assert "by_alias=True, exclude_none=True, exclude_unset=True" in pinned_route
    assert "getPoolOps(name, chain, type).executeSwap" in sources["gw-pool-routes-v217.ts"]
    assert "PoolService.getInstance().getPool(chain, network, type, baseToken, quoteToken, connector)" in sources["gw-trading-common-v217.ts"]
    store = sources["gw-pool-service-v217.ts"]
    assert "pools.push(pool);" in store and "await this.savePoolList(chain, network, pools);" in store
    fixture = replay.load(ROOT / "gateway-pool-fixture5990.json")
    chain = replay.load(ROOT / "public-univ2-chain5990.json")
    registry = replay.load(ROOT / "gw-mainnet-pools-v217.json")
    row = fixture["mainnet_pool_registry_entry"]
    assert fixture["hummingbot_market_connector"] == replay.AMM == "ethereum-mainnet"
    assert fixture["ethereum_mainnet_swap_provider"] == "uniswap/amm"
    assert all(row[k] == chain[v] for k, v in [
        ("address","pool"), ("baseTokenAddress","token0"), ("quoteTokenAddress","token1")])
    pair = {row["baseSymbol"], row["quoteSymbol"]}
    def eligible(e):
        return (e["network"], e["connector"], e["type"]) == ("mainnet","uniswap","amm") and (
            {e["baseSymbol"], e["quoteSymbol"]} == pair)
    assert not list(filter(eligible, registry))
    assert list(filter(eligible, registry + [row])) == [row]
    return {"fixture":fixture, "pinned_source_digests": EXPECTED,
            "documented_pool_registry":"https://hummingbot.org/gateway/commands/"}


if __name__ == "__main__":
    verify_pool()
    print("Pinned native registration and pool dispatch match the explicit offline registry row.")
