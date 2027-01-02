"""Exact, reviewed evaluator-preserving source changes. This file is covered by SHA256SUMS.

Only pin a source bundle after verifying unchanged projects, execution and
grading against its predecessor. Never regenerate this table with the manifest.
"""

TWO_ROUND_BY_SOURCE = {
    # Full Challenge 5 and calibration use distinct raw fingerprints. The
    # Challenge 4 cases, prompts, schedule, budgets and grader are unchanged.
    "1e8905531de00b72d7c4fc1fbf4d4f9a3d40a90f12a85ea3f01dd53860ffd081":
        "272e63e8265882eb8794a33b2f0affb275520fc064ee0f8b18a37c4426195e1c",
    # Supplemental audit and unranked pilot. Only Challenge 4 uses this alias
    # in the two-round runner. The pilot binds the raw source fingerprint.
    "ba02032dea0d41ef7a333db3f5a316be0f6e6a6974f23ae7aa8efdd5c56ca3c0":
        "272e63e8265882eb8794a33b2f0affb275520fc064ee0f8b18a37c4426195e1c",
    # Reusable model inputs, session provenance and portable reports.
    # Same tasks, score totals, requests, worker checks and deadlines.
    "84025c4c1183dd3a2bfd2d6ee3b7ffac4dd1f43e4a0d13338a33b9e48713bf32":
        "272e63e8265882eb8794a33b2f0affb275520fc064ee0f8b18a37c4426195e1c",
    # Scorecard presentation only. The original Challenge 4 protocol used
    # the full controller source hash, distinct from the Preview 7 ID.
    "1bf2f30d77870f5e3a6358e048d3e642252a12ef690b1dfcb3e0a74b10be26df":
        "272e63e8265882eb8794a33b2f0affb275520fc064ee0f8b18a37c4426195e1c",
}

EVALUATOR_BY_SOURCE = {
    # Challenge 9 pilot revision 2.1. Prior tasks and worker controls are unchanged.
    "5e0e93490491a85395d358dc9a948fcd777729b2b4c17f79c9b0f6ce56b147a1":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "0f105c5d4b6e5ccef47aa31ef4bcb6ed1b53c8827e1fb05174e1cac02b410791":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "21c4d1ba641b8f9afc51ec3999bdf9b85f3adda6453d91b3ce3e546f824e5b86":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "1c2b2497b53ebd93f5a49396921ca3526f84b5593f8352af2e4e0765c911bc93":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "4e47420b6f9b3cbd787f41b2371a316f945028653577e7df4f5a3d2f0f95b3f7":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "a6b874fca5dd7f31461a5201e732f3cd48b413fa3fdb9b3b159e54952c2abb4e":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "2136ee90f9caa784343f7bb7cc19ca042448d4b0600d80ddf6d5003ce791c0b3":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "86806059581912a3b3f68ad5c731c0f322c7983fd036fa68ab5614afb7e82489":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "a3684ba02b1979c2edd14716f7286674026c64a5c4f204e1a83e1429066f081e":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    "3ab27630890d3f6b1e31f07535749615f966bbca28c4a0e42ea400f103182888":
        "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962",
    "ff0de398a517d6e3aea6e6d5975a56b1b48e5e8f8133e78aaba46b8832d355ef":
        "c6046b5f96592a73c75cb1d7c5cb70be4366ce300f9bf5697db0c030f153f301",
    "19be09687eccd156b2e2f3af714ae158b5363420d95a8678b59f5f14c5fd2ed7":
        "0634e351346a54db327a1712da70b1edb096240ca51767cd2f6778ca46a94449",
    "23d576931e3824813517127982503e9b69059c2897f64fa93afebd2320d0731a":
        "997d55f8ae390115a33fc41ba59c8a23945d3825a7f7b852fc4ae0764c78397e",
    "2303b3f2e5515b2cda360e6a5ee81ae224d55edfd69c2a9d987594217e5f779c":
        "6cbb2f69ec00b0650de204cd71f57660ac200b3d9be7cf4bceaa22681a2722aa",
    "5d8d4babb8e9300e17c473fe38f1f2b8a8bd084fec7ec49a79ec5f372445722d":
        "1c58e217d9bd10e08ebe98a903bf3a33a516e1ece57ae5d22f12828cea74a653",
    # Challenge 9 pilot revision 2. Prior tasks and worker controls are unchanged.
    "355c85198166371699913c3b618aa42bf58c28f525f1537566a07ad1c877ac7b":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "03dc2a8f682c3f14568a06d2255e2c2da6e0290bc73af79e2548c0f612bceb66":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "cecc3514a0cf982bcb223efe6f13cfc314ce06f08c15bb8eeff3d59b4c4617fc":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "11d12b7ae1d338fe23b3621fd46ed517e68b5349ad78062a0a39a8d9fb7a4c6e":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "37c199eeeaccc3862b0ddea74422f68d21311c87d3a0799e7eff7a5e0ed7f2d5":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "a55bbee4a09ab6e64d65d530339cf90ebe2849a576f53e90180d3d080464c008":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "d4160b7ab675cd54b9b6bacbfb06a18e234efbad40b66b9e2a722c1457fed1f9":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "01b8f61501c91efc53d6624a660c896583a94e7268e1f2ce6bd03fbbeab827a7":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "17b5eeba8a302fc88105c7cc41f8f040f6c7be13b65735b3fe09e1c5a23c9904":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    "16c528f36dc60fd30d2cfda947e438307c629eecb7e8f54775bf1f1db40ba086":
        "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962",
    "08fda5dac2e0fcc58ae30167a7d2cf2cf59ab57a2dd1c2ad9b23355c5465918c":
        "c6046b5f96592a73c75cb1d7c5cb70be4366ce300f9bf5697db0c030f153f301",
    "8acf828a51ad3a98d5450a8331ff7041ba9d086733beb6e2a2cce07d0c9b6d5c":
        "0634e351346a54db327a1712da70b1edb096240ca51767cd2f6778ca46a94449",
    "8cc8f73b76567f7ce955c59313f5004f86c40f6db017961c7ae9798aa36092b4":
        "997d55f8ae390115a33fc41ba59c8a23945d3825a7f7b852fc4ae0764c78397e",
    "71bbef83016f49a44a0e1f388822522914ab85eacca46445b4038b7eca3554ad":
        "6cbb2f69ec00b0650de204cd71f57660ac200b3d9be7cf4bceaa22681a2722aa",
    # Challenge 9 pilot. Prior tasks and worker controls are unchanged.
    "b400ae36db04c390f77780d2b0ffa4738702df962fe5cfc004b0145505ed721f":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "b87f57c5a4d4c1acd3a402cc35daa31ccfd906f55feed51de70c35cec6f2eed3":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "3fc00fdaea213f377113d34e72006e0416a68f7f6d6ecd1f7c565d1ef1a8fbf7":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "fc43ec101d1c30885655972a05bdce0de0a6eac4c13783408ce1b024ef7a9f59":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "ae3f7c2e4369f210f894e7c48cb8ddee7016fd457c963b26ca6b8e455cbea8c1":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "dc60385f64e4cfcb38263912925f0e6b54a997e3024d971fbb627e6a234a9a11":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "0c37446baee3de08414a38f165dc9c7c8458b06c1bd70ec645bd22cfa83373bb":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "f062c060dad14861a616f05b53f3d4c3e00edb1d5fd4f14cdd5519c928c6ebcb":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "87cfe4ff017878a330b72121d350a60c48606b3551d9b825abb46d1630c7b684":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    "ae99736f2e9b30ab6ee921792d4f7bc8d1cab98911716dca65fc4fe3d4cba049":
        "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962",
    "185af06136c484c85a0277b028e497a87b023db8282027eb1d024f52d82755ec":
        "c6046b5f96592a73c75cb1d7c5cb70be4366ce300f9bf5697db0c030f153f301",
    "257130e04953e2b6eaf664fd70b5095179a2e00ff983ec8a2b854bd6dfc9d834":
        "0634e351346a54db327a1712da70b1edb096240ca51767cd2f6778ca46a94449",
    "b69c3f79fa95d1dad5ee5686d318026cc334cf6554b53f97c923c55327b6a021":
        "997d55f8ae390115a33fc41ba59c8a23945d3825a7f7b852fc4ae0764c78397e",
    # Challenge 8.1. Prior tasks and worker controls are unchanged.
    "e1ab214c17455ef781b4dfc6927b8bd5f7c1f4fabb7d32ad6b62c0f238259329":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "73a4426310650de0d037579018582b95a8032c98fdcc21344a23e7d4fed713bc":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "64ca47b15c12ed3e7fba7a9e294907b7533ccdcee3d737277a7d3576e092f5e5":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "e2f31c76007aeaba6fdd425c6ec7762b8b3f608d57874943d24448fc86dee088":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "3afa1a0c9f7610ca0a0cf87689f28561ac6aa5d01963d2735392911d4554d7ac":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "d78d470885b3c0d010754b8562545f38413e81852c381860cd8b22c90745cbcf":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "61304f577ed3a48a4d66d382471a8db09dd17cb89ceff5e4fdcf337457fa85e8":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "37c230a2d6f2cabe53b94037775ddbd26395658126b3cd9659826af9eacb6d2a":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "162d6f7e1b5e1658f22a86966d2c6e21392033127a8deed893278438f6648002":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    "7e872e1452c87c198c688be30b1699de491f57ef0c1e205837a1f7eb2296b4a1":
        "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962",
    "85a0416bd1e842ee1bcb4987605c3d6293fc5385514370f6136927d17e47c4fc":
        "c6046b5f96592a73c75cb1d7c5cb70be4366ce300f9bf5697db0c030f153f301",
    "061f1372802c64137369e90edfed6b155768a02d21baf12f35df0395ca5b3c00":
        "0634e351346a54db327a1712da70b1edb096240ca51767cd2f6778ca46a94449",
    # Full Challenge 8. Prior project definitions and worker controls are unchanged.
    "b0b12a3ad61f4ad10c333f2a29bea8f889a0afe65fb249a4356d37caff2ca1bb":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "e7e55b3270dfe917bd7a9bb91de1bb9c9716daf12ab566487f045b317c715b22":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "424c3fb66d8cbc565980fb84c87de52975be52522c65aeeb83603fe93f64b297":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "c57ef733a95f463d9bd75b1f21047108bf468373e929ca8167ad69fd89d03a2d":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "41c9582ad045d00d48513c6d75593bb70dcc07c9eb20c515c18bf9a9f7e88b03":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "c785e0d799196d1d8e9d0ef1fa2fab4784845e0ab97e322dce6246329d780d93":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "2e572b3babd634d94591d489d79b894e9a6ff59d3c84983c71823f45d7e00528":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "186de15e0dc0dcfddaa6eebd9706ceda2ece5fbf85b4253740983e002c640401":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "93f0b027ae60814965b7ef90de46258171540bc1c7120c42891bcc8266442668":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    "ecc220a7fc55a2eae88b0c0994f687ad97795097ed1c60fa7d921c7eea158105":
        "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962",
    "ef5010e971ea4a2b7c2f06a56c4a08e6f5121f7ee7219a99ac1f63840a3b22d3":
        "c6046b5f96592a73c75cb1d7c5cb70be4366ce300f9bf5697db0c030f153f301",
    # Challenge 8 pilot. Only earlier profiles with identical tasks and controls.
    "cfbaaffb6602da29051403b7e7fe49b197a7e4e81961b0ebc5fa08bcede55408":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "cda11cbb212ba6a514ed98c2b37b6cf8b002fe16cfe66aca6d5ee137c523e6c2":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "25b0de6742b95c80c02a0904e2b3c50bd99b7f8f25c96cf752cc2788e943375f":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "b9b680de41d8518e6a851c4b2e8151e77eceb4a7c828549769fe20083dae9734":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "e39602a24ed00bc1e3715f6ced6b9acd3c2f9c1ec84f570361482cf0bc32f7de":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "5c6828fd78fb488c357bc2bd82bf2eb06451551f7821ac7dd4fc0bf631eadc69":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "5033c8a4eb1af845ae0dad1b98dc6ce0b0f1ff521dc4246bf5cbc61581e0b49e":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "28034e688c70dfb9b2a9cde56e58cb424223c794ca9aae6e24c733025c409533":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "d3ce88b944b4563fe08c92f34bb4b13608a3599f895383d11e152601259faf72":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    "4fff7084ee6e7c7e8dfe6404b4a1046df2d0613166c4765719a02c48d22a6dc2":
        "46bb36bc60a55668fced6eb84353a7c010f5212eab8d7600ca85c7952bbac962",
    # Unchanged controls for previous profiles after adding Challenge 7.
    "6c8bd12ffc9d2f3aa7978358349ce38d5446be5c2d9e2d737bd8dc84d7568063":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "2d13e5903094d14e678ce123ca288c126f4599183f399bf4ad9b08fe6389c2ba":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "b53659c14e104145dc1cfd3225c2eced794cd8a0a9aab9e5796adc822df1a1c4":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "0e07be66cbe8aa4a407c01a80d68788c2997421b469ec06196a4491038af9161":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "6b5f3bc9e3b84852fb29396111c1e35220ae252378dacdc6b8ec7a3bbecba70c":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "d15275e32d98a9146eb440a6a22692d514dd140f31a2c88bcb5324bb020c62bb":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "d5aca5ea43d264c53bf5da2bcdb1def6c30893825e363548e7d5d9a3a26b6fbb":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "6a79ee605df8ff9da430843375a4906f8afacde5c58a3c1fadd2d6fec837baed":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    "461e282893051e70b490c299f77d135601bc18ecc4b61e7a1ac16168bf3c8101":
        "a5cf0caa187336f97eda9c0ed2310e2c8d9a95e3f357937d9175efa2680e31d1",
    # Unchanged controls for previous profiles after adding Challenge 6.1.
    "35e705d3d01b0418c5322aff90dcedea7dc8b639fef6c5c7c91faebd9f59873d":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "5fafbb5b194ade6d315203711a0d07b4da17c5df203bef4874c92b7d0fd21352":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "a3f30bd898fdfd02d309671cea04ad4266fdb2eb201a625bc611cbe11179f3dd":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "f66ad9813bfced56a6f8c30a502c2774af081e12bf469b11f6f9f89b0dcd38ba":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "e536168582a68d468b47930ee3f7c5b84059552197fee88d11810554a06b858b":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "50b812a9c368efaa24aa08150649880e332410a583fb55d00e761403796dec15":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "500a1924d9ccec514719e6aa2ebc26100a61b469a1af26de77b33775c241cce6":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    "04e25c0cdea682e81090371f365d26b55b39a5137c1e236e75a1cc35ee2e9508":
        "8656f2c664dbd08e5545db19a0bd9855d8244f869b2a5e0872b58cf548831991",
    # The controller now includes the pipeline builder. Prior domains are
    # unchanged. Preserve existing receipts only for these exact inputs.
    "ae8279a3a3ab7d650ab8ff4345ce1a0785c13d4d882a82023b20c99971a53194":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "30b4517f1ab7ddd1197a4865b8ffb72c887b6fb32952079e1aa2fb6329f8199c":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "54419bf1d8806c7f2cac0ac6d3f771bb5fa34772daf28ac51d1169eae5c01a68":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "32df181745dd5532253f338af3bdc12eb29e04fbd463f2e082c1f1e44cbe2539":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "65a54e2390fe9efe3af10eca2475b9fc202450875c6b671acbb8f61820fd12c7":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    "a9ff0e38e8016c270ee8d7eca76cff118e6af9bae45fbceb919079d966a5bf2f":
        "a7c9df08ac7eef4694a7abc7b42ea00b42677f6cd30ce3045e2ae6e6c8232802",
    "4e583b6d5a94439507a9a22ac54692e09ddda0341d4de8456638737946c5df3c":
        "ec297bff51d48dc6d047356c8b4129fd653a4be8cdb5a58a1e802d777d7925b1",
    # The source glob includes 32 new projects. Verified the previous five
    # challenge profiles against be34e29a92bf, including both pilot archives.
    "1a9ae1f9b3ff9209ea31f9dc166ac0a1706954c0b7a4e2d04f0d82f3cc7ff333":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "b359df3b64931ec2d0a0373dfd476770d5d4d758ed716c0caaf3571c56520465":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "1712ce3b1565336095dca1c44256d7c520c4354f1eac00f5b4be86143efb4f70":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "bec6fd8b7a96b3f2ad790020f73098aaa26919dd37626de11f6b32386c26661b":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    "6458f762a51c6564e50383a4e378219db3140b37fa0facde5c6f30a67b5b075a":
        "8cbabb6add00adcaffb85c51e205d9a969d299c0fb56509c1801910e36da041a",
    # The domain source glob now includes separate pilot and diagnostic modules.
    # Existing task descriptors and controls are unchanged (Challenges 1 through 4).
    "4f614acafd8f9d57e60830deb96da6354f2e3705029ae370b96c177c4e7e1cab":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "b7a464233f111ef8900b6992fdca7ebe496013a62ed3ba352e96b17b83d3dfdc":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "207e56e6404a4794be0bcf57d5c81e56ee64201b3a4e5fd54f8b102b4ca2293f":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    "293b1f34539b4c2512290887b62d878e930005dcc74bc8434bca437e9d4638d9":
        "f72e3d137652426c9673b7f9d8ef7f8111f9a137161d948316f20357267a7bef",
    # v2.1 changes cp11 and cv14 only. The v3 worker, shared project files
    # and domain suites are unchanged.
    "810e3284bc9337bc25d4ff24fe33e35612f199909bf946544d06d753f6e620f5":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
    # Only the fresh worker build in tools/operations.py changed from 069988b.
    # Existing workers, receipts, tasks and grading retain the same v3 identity.
    "6fe3e3f5312250335d72bda4d109b450eaa0bb6cf89564e0fdcbb905d55df194":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
    # Two-round runner is separate. Legacy schedules, workers and task
    # descriptors are unchanged. Only the legacy CLI uses the first alias.
    "272e63e8265882eb8794a33b2f0affb275520fc064ee0f8b18a37c4426195e1c":
        "023ae2e11867621d52f9a477d7cfce0e98545d22347c9be436ecbeb92c00c2ac",
    "fc0636f78f13107a79cc878a8a061ad11ae290e2ff778e48533671d98d61120a":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "1b17a9b349d3f0d6888cd4a47735d7f7faf8b92880d4a3362c2142af0f12d13c":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "46324f65ef78c4ea732bc403017346bcb1e9e52f3dd0873ec7314436d6ffd10e":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    # Comparison-only statistics added after 5901943. Same Preview 7 evaluator.
    "86525b2bc8641423ec8ebecf2cc8e1a978b3da9c27640c897dfb702364fc6d54":
        "023ae2e11867621d52f9a477d7cfce0e98545d22347c9be436ecbeb92c00c2ac",
    # Controller and domain case relocation from 85dc294, in order:
    # core evaluator, Preview 6 controller and Challenge packs 1, 2, 3.
    "e7d496cc825249e73902d89bfc406556dd52da294fec9f39b4fa197f92ee8e0e":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
    "ec04dd544257923d3d726e4bb07cd19d6acb8a78d7ad6fa79bde4d34ceb46764":
        "108fd0b7469fb85c3d65b37303cfa5c9bcc923d81f907631493bb2f58716898d",
    "29ccca5e858555144f749878d4dba5f4530ed7ae14da541049b39bd1efa6da0b":
        "6c7b831d2204e36641caa808b1b5b6bec5077318da1c0a9347fdc2373e575e67",
    "b517fdf1fb1de08b556a791ef383e47dce592f2a26e49d2e52fbda082b096271":
        "9572cd424052da075a4f1fb3a1aaff321be3a919ea0aa587eb93da44a53389bc",
    "fcde2e2085c8a1e83750964efc446e5703a63a7d2c2183b0204e9ae8915db6f0":
        "3708f9e4dabd74e5eb91ad9141a4705a3ed07bc22a8527a925fd6185cba2fb4f",
    # Relocated core projects and macOS controller support.
    "54e7d83343eeb37bada746fcda58562b7fc966e44aa13e517da1ea8eb764f9a2":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
    # v3 status CLI -> evaluation release at af1fd167ec0f
    "0ab01582c23e10a42ea7582af71daadc37f39c236f9d08e141366ce56e90ac78":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
}


# Preserve the exact identity of the separate, unranked eight-project pilot.
PILOT_BY_SOURCE = {
    "1e8905531de00b72d7c4fc1fbf4d4f9a3d40a90f12a85ea3f01dd53860ffd081":
        "ba02032dea0d41ef7a333db3f5a316be0f6e6a6974f23ae7aa8efdd5c56ca3c0",
}


def revision_id(source):
    """Preserve prior identities for the exact Challenge 9 pilot revision 2.1 addition."""
    if source == "3808b5e3d39c71147c6ead63267fcb3d1600daf348f9735eb23e50d3d8983a25":
        return "bc3abe93f7f121cb23842449126edb656724ce28d47e7d5155825b2e2fb58162"
    return source


def stress_id(source):
    """Preserve prior identities for the exact Challenge 9 pilot revision 2 addition."""
    if revision_id(source) == "bc3abe93f7f121cb23842449126edb656724ce28d47e7d5155825b2e2fb58162":
        return "f9b2c5652cdcefd5ada402d07597471f6657e86699ad2276c397570000cc40f6"
    return source


def revised_composition_id(source):
    """Preserve prior identities for the exact Challenge 9 pilot addition."""
    if stress_id(source) == "f9b2c5652cdcefd5ada402d07597471f6657e86699ad2276c397570000cc40f6":
        return "bac2544d4018e449b74c13a27676faf6a485316353b62308258c284cea231be3"
    return source


def composition_id(source):
    """Preserve prior identities for the exact Challenge 8.1 addition."""
    if revised_composition_id(source) == "bac2544d4018e449b74c13a27676faf6a485316353b62308258c284cea231be3":
        return "852b27317390cdb1bcb490af69de66f50573c968ea999a1f48c93c2c6097908e"
    return source


def interaction_id(source):
    """Keep the original Challenge 8 pilot available for exact replay."""
    if composition_id(source) == "852b27317390cdb1bcb490af69de66f50573c968ea999a1f48c93c2c6097908e":
        return "ebccdd69cad67ffdc418101c89312f4da9b4c9730f97060b659d1c7220818efb"
    return source


def systems_id(source):
    """Keep Challenge 7 and previous packs stable across this exact pilot addition."""
    if interaction_id(source) == "ebccdd69cad67ffdc418101c89312f4da9b4c9730f97060b659d1c7220818efb":
        return "34c719400cb8358c2567205076ef8bf45529abd664d7bebe1413a30afd04172e"
    return source


def scoring_id(source):
    """Preserve Challenge 5 scoring across reviewed diagnostic and separate-pack additions."""
    if systems_id(source) in (
        "34c719400cb8358c2567205076ef8bf45529abd664d7bebe1413a30afd04172e",  # new pack
        "6c5aa5817ca15ab35cf895f5038e823056124d070d602213f4e947b5eea271f7",  # new pack
        "b81fdffdbabfaaf7e9972683145d997c2bbdd0b0a02ff746d54bc5af699ddf30",  # Challenge 6 added
        "46a509db01ed09aa5897022a9ee80909d72f6ae7c1b11afeb5d61e706e3212e6",
        "2053a6bf554ac42978f6e21c87a57bcddd3f82feaa022c5b459ed750e5f7f508",
    ):
        return "1e8905531de00b72d7c4fc1fbf4d4f9a3d40a90f12a85ea3f01dd53860ffd081"
    return source


def pilot_id(source):
    return PILOT_BY_SOURCE.get(scoring_id(source), source)


def two_round_id(source):
    """Only these exact reviewed bundles can match an earlier two-round run."""
    return TWO_ROUND_BY_SOURCE.get(scoring_id(source), source)


def evaluator_id(source):
    """Unrecognized bundles always receive their own identity."""
    return EVALUATOR_BY_SOURCE.get(two_round_id(source), source)


def pipeline_id(source):
    """Preserve the historical 6.0 protocol only for these exact source trees."""
    if systems_id(source) in (
        "34c719400cb8358c2567205076ef8bf45529abd664d7bebe1413a30afd04172e",
        "6c5aa5817ca15ab35cf895f5038e823056124d070d602213f4e947b5eea271f7",
    ):
        return "b81fdffdbabfaaf7e9972683145d997c2bbdd0b0a02ff746d54bc5af699ddf30"
    return source


def revised_pipeline_id(source):
    """Retain the corrected 6.1 identity across reviewed additions."""
    if systems_id(source) == "34c719400cb8358c2567205076ef8bf45529abd664d7bebe1413a30afd04172e":
        return "6c5aa5817ca15ab35cf895f5038e823056124d070d602213f4e947b5eea271f7"
    return source
