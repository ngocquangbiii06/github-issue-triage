# So sánh mô hình

## Nguồn dữ liệu (sha256)

| Tệp nguồn | SHA-256 |
| --- | --- |
| reports/frozen_test_config.json | afda23212cccc660b9e37e87a5d2a88ae4404e3a58ebc0f479594e92763a3c5a |
| reports/llm_test_lock.json | 7d8149df0c326760d04c9bc6f0832db4be2d7c5cd66beea60dc39097c6809f0b |
| reports/results_llm_test.json | eaadb463d03dc9ab0758f193f0c23c337d346c20663af1828069535ff8fc30f3 |
| reports/results_component_baseline.json | ff7e6658e9834a5b5d963509e9edd21793ba4479052cb176b4acea7a94dfc616 |
| reports/llm_test_predictions.csv | 461a1c2c4d9721289f3ad874dece5476a5eb58667d503cd5d2895dd565c33d4f |
| reports/component_baseline_test_predictions.csv | 1337cac5ae676a64d088c00d328696e0e20b73f8d76d0c7a47ffcae288b5c033 |
| data/processed/issues.parquet | 11f4532cd6f7867fe853d08fd9f8cddfc86042f09581515bbdba2ef06687e6ad |
| models/tfidf_component.joblib | 15c39c10997ee4be726c7f5e0b8170e4ccf2c5800e68878ed31c4c60413f3771 |
| prompts/component_v2.md | 56e1ad3cad9338a01624a1b673ad0dd2f9d502605058601750171358b87af0db |
| reports/results_misfiled_baseline.json | 11fc0dad049aa7124982018aebf8f105d377a64d2209a906cc92551440fd4f10 |
| data/raw/issues.jsonl | ae58f5b8eedc975e70e49784ad647ebf8055ead2644f2f207dbbe808b0735217 |
| data/raw/events/11883.json | 5a381911952cbadca7f7d658bccc4f920decc9813c3d5829e650765345a1a06a |
| data/raw/events/11888.json | c3976b4f00c69e095be1c512101c448aa479aa721438ba315b462657a3bbdf73 |
| data/raw/events/11891.json | ca58064251b4215f137b5a38b2855fe29996295e1da8da94428f3dd867e02c99 |
| data/raw/events/11900.json | 5842d34a737ead0cdc7ae17e150fa60dacbd4a8b1c7180be6c4e4112840ab040 |
| data/raw/events/11906.json | c44146ff9778fd1f93cfa867b593b31f2784aa1b57ee0bcf3eff6ecbfed98632 |
| data/raw/events/11907.json | c4a3c769d8abab0a6b14e1b5bbc610e76a243fb49636952c8ddfbd2a4a5dc9b8 |
| data/raw/events/11921.json | 6a3375028155c148e84dcecbb562b4888eb72eea2b26840ed65d41105c68c145 |
| data/raw/events/11933.json | 2014472e884c94a018052543da58707b636d5dbe36495e9e00ecdbbfdc7b115d |
| data/raw/events/11939.json | 8917724f47ed6aa2ca0c93df1ef5605bdf177900044117b7285d54d4535292f7 |
| data/raw/events/11949.json | c7b1009f158608ac9ada92009c90bae8599ab571a4b98f77a86538c547d44bb3 |
| data/raw/events/11950.json | ed5f9e0208ceb83c7ec6d04d8c602b01f48f455d7bb2d821225675f84a8398c2 |
| data/raw/events/11951.json | 8709ddca60bf232ba04cb8d8c11aa6982bff053a57f370dddeac298fc96748ae |
| data/raw/events/11960.json | 4f9e8c9b98f900e7c0ef40badae74586ba934236843dc2c6d1a846ea26f6ff35 |
| data/raw/events/11963.json | 436bd799921ba6415aea76a70a4254407afce0c2c74e893a491624c68c2562f7 |
| data/raw/events/11968.json | 4f617cf00272a5f6f066bd2df7b397d6240394663367b7f899450f10c7707c23 |
| data/raw/events/11970.json | f6a2d4189787e04cf68a2c592567e22a454a80dd5d88bc7a0541d1b562eabf34 |
| data/raw/events/11972.json | c60be42281cf4449295769bd95e76f493f14f958147937a8171ca1f00af6ce28 |
| data/raw/events/11975.json | b48c0db4fa303f767621019bd947d7f9e8b68641a793121408912886781988d2 |
| data/raw/events/11976.json | 64f578148917ee119b33f12bba1515adfcbbc0f3b871a28dd8876666e68ab8da |
| data/raw/events/11980.json | f3d4989d63f5a0be503375f1b26cd0e943c008d8af8e7e04ce43e8ace475ea4a |
| data/raw/events/11985.json | 2b5e76b42b100aaeb1d16c149f621cc1787e781f0c8a7ea68b6928bebb6d77be |
| data/raw/events/11991.json | 4ba32c62756be27ce5e6bba70e53bb8d3ec3cd0a81385f3d3f47a3819ae7ed2b |
| data/raw/events/11996.json | e232306ec5e223f8a6698218dbd559db408da32b32819e1d26663f9156db14af |
| data/raw/events/12004.json | a192f483fe808db3f30734b5f4120b4508192485a32f62f7417bfa2255429fb3 |
| data/raw/events/12005.json | 17124149218965a8d8bc2d3a520a538c6d0a2ed05be9c9ed46a7725183d24695 |
| data/raw/events/12013.json | da457975d8da8ae1c56ec6cb528c5ecbde901e3d806151f43bbd2425c566c313 |
| data/raw/events/12016.json | 01b149f7aa37e446111e8abb400f6883a278eaed6aa759ff802c0a70c826676c |
| data/raw/events/12029.json | acb3197ddcd6926801f35cb2c8c97efee6191bace2ff518f59a30941dfe5ce9f |
| data/raw/events/12064.json | b336b79eaa455ab87c8a21dc9de87ff1726d4c3cf5fa9326bcaa49265aaf8ef4 |
| data/raw/events/12067.json | 27878826af96207a815032d4df293c55f3e458054570c1d06640cd582ef2da2a |
| data/raw/events/12068.json | 93576bec1fc51d86ef6b08fb01b23e0893a70229185c38511ff3983e435ff3f3 |
| data/raw/events/12071.json | 1aca0c460dc372f46f9dba4830d096afce6c55a7b5049a7afd7f1f05cc2b2673 |
| data/raw/events/12079.json | d030195299b4d393aa550a8e98a8f023c4012c682a3d77dd3f45046fd9eac667 |
| data/raw/events/12082.json | 2bac528b202eff1872e5a5a644e1d3737debce5922c5a3628777d6655e92c95c |
| data/raw/events/12106.json | 7d5637edcda639fe19e809ba2ed1644d339fd1b669706315d58ff60c9d9c75eb |
| data/raw/events/12121.json | 2244c74492868b5faad5e9237e60b4ba9faa2639d338a0b551280d50ddc81ba2 |
| data/raw/events/12130.json | e74a4bcf56b3303405b9fb6438f7e12efd4efbcc51f6df796a67eaddedcb26ea |
| data/raw/events/12136.json | 0c22720e946958e94d5c8f244b591a3135000c2a096ca7319e0c602569220100 |
| data/raw/events/12144.json | bad193f70c8a2c2d3bef07a5023065bba475d72856a26ed10c697132706dae29 |
| data/raw/events/12146.json | 5d1703f06e4d3c21313f4d4c766849484807dae217b5cc362811ba8b06f0b43f |
| data/raw/events/12149.json | a3faa9198f3b2304bfff0c6642e5114e6e4f17d96845a704d2b5e1f6b52d7c9f |
| data/raw/events/12165.json | 2996cfc13229f7f0f49d193fb9ba2460c1a1bfe4fb949c092e04facb1c238628 |
| data/raw/events/12166.json | 4c04f3ddd2642afdd5206f7c2048d9f10461af7c5d9a8548d29ed010b56944f3 |
| data/raw/events/12169.json | 781b1350c9bccad8266e00ce640f688b2704da7d072aef97c0039913a292b4f3 |
| data/raw/events/12189.json | 818f91fe4a9e3e37b43eefd51f212468243b4631b167118894bc04bd248d50eb |
| data/raw/events/12191.json | 9c5809cf91810f6ad803936e5c3d8cd0361f10863545532400e825d9a4f2f568 |
| data/raw/events/12193.json | a72e93c7e89e67e3caafd5201e73d312e3c1c3c9dff182704c33bcbb646a55f8 |
| data/raw/events/12205.json | ce74d1bd4b2dbbc05a24ba0da890ceb52ed003f2385efe2c494779daa73cb579 |
| data/raw/events/12217.json | a044ef4b402a308e776d4fecd36bc6f03f86bd3bb6c7e78cc5e29204f298ef04 |
| data/raw/events/12227.json | 96c4953b9063063813bcd79945a2b3af93198907f48dc7b07dfaded2174d65d7 |
| data/raw/events/12229.json | 5bff24e7e146d773fa6f6133e7c5b7e29374c71ef815a45a36457fd3a8e2f7fd |
| data/raw/events/12230.json | 897d8e9aff2988250b2e4e7458420a05ee7c2cc560b80a46ffccbb801140d0ac |
| data/raw/events/12237.json | c5e9d4e18e9a72dd112653a961f386983629ff1fa0a9eca2f40ca005ae66ee9d |
| data/raw/events/12238.json | 6feffbb940b0122ec6c3e312ba78ecf2a55ee88cb9c4dbea59a62ac8bf57ac64 |
| data/raw/events/12243.json | db07c2249f135952ad039dce0c15bfc637250dc496a79701005ed077a1bb9731 |
| data/raw/events/12249.json | 493b356d264b116f464e975bde63396ceb316a51e18d12070f44a4d68a2fe076 |
| data/raw/events/12268.json | 39392189f1916cf3a91a947a042511a153f8b5b971bad86ebb5c9118672b3063 |
| data/raw/events/12276.json | 1ec2775cc15ac3ac16a17f3e3933b91a1bb8f7524b8bb3c42f1499965ee599c1 |
| data/raw/events/12280.json | bff20c6a73cb910c8273a10e9eaf5be24935532ee7c3d6dbc4c182ccb248f40c |
| data/raw/events/12293.json | b8577d25af78f6e7031dd258d9ee21a617b7e05f0b0fe4f0d5a5b246a8b9e9dd |
| data/raw/events/12298.json | 5352a16b84a0a2b6d1c89b8cc154a8fc2024518709b78f6cc2119914babc4aec |
| data/raw/events/12302.json | d29661c578b110db9dc98607d35e032d537acecc7ce027a62bb66c531be8139f |
| data/raw/events/12308.json | fc8dab0a84066be2d82fc68f0d0349987f78b028072f8c1d4b0d3efd5aa5892a |
| data/raw/events/12311.json | f687b50f7bea289bfde255ef062229d1e360b3e197eb48b789f7a2c0964135a3 |
| data/raw/events/12315.json | 98569c3ec554241f0483aa0130885befedbfe4a0327cac0da924135d939d778c |
| data/raw/events/12317.json | f69ae23bd2bfa71f2dea9d133b62cf3cc947573890bfed1773a99d82b733ff55 |
| data/raw/events/12318.json | 997f8bf11edb68a576655cd0296ebec74744bc3e632008114c086cfd35d2395d |
| data/raw/events/12326.json | 57853c059993d3c1060465a40de4b40d31009f30ca3fb571f7736ef8c4acef4a |
| data/raw/events/12340.json | 7a159ff90e9795aa9d1c54786a18dd305df94a2c022df0bc8d218916f3dbd264 |
| data/raw/events/12349.json | 80c5f76c63144260cef69e51380f52380c87bdeb8aa12438d7bb142378f764e2 |
| data/raw/events/12355.json | 701f3f983084a1c53f511bc3c7587176054240c1c9d3f3d9a0975543028582e8 |
| data/raw/events/12356.json | 32eb8e72e2191c18e55707079663a5bfd06ca31145a2ef8a6bd94ef559831ad5 |
| data/raw/events/12359.json | 8fe91c53eb72d9c5897f609b73e70da5fb399a8be475e192b9f6c08dcc61cf41 |
| data/raw/events/12360.json | 76ba7fac4f16ae502afe5cd21b359ebd7811e8f28ca5681b2ca5881f4b5aed88 |
| data/raw/events/12366.json | 75315203dcc8151fa33fb94bf6eb6d3d83939aa4c2cd05b565c6e645e8cc93d1 |
| data/raw/events/12373.json | 29704ec4e433ca526c8babb09b526f0acbbcda938579589ba73e9e1fbd7f3805 |
| data/raw/events/12374.json | 99d64ec289a36f33d1b2e2a5d326e2547064022bb4570dfdf7c5ece6a2091d8f |
| data/raw/events/12381.json | 28dc3dba8f85baba0bc1b1d03c5bda6a13106404847848090ffc73e9d0520cdb |
| data/raw/events/12386.json | 1144fd1d6d10841d473db739136dbd7816d3f36541e9123425f940cccf52e5e1 |
| data/raw/events/12387.json | e8dcde9573824870ba28dc0d92b2d34fe95aec757d0fd3663ef1a09d80aabe56 |
| data/raw/events/12388.json | b0af5aa120c2ae4a1d52a6b87a6fcc814df0fe75b28605e518d98f4029d44f8b |
| data/raw/events/12390.json | d5d40251ae4a57d10e1577d1d26b568ddb6976efee34d67ab2f388078523b753 |
| data/raw/events/12391.json | b4a9354ba95fd9824c887ca0a0df04bca5a6407b34049e14eb0b7ef4ec2508ef |
| data/raw/events/12392.json | 60ee7791601c7f0b80f8727db71a155b031cc7ecfb82c63af8850679bdd77dae |
| data/raw/events/12415.json | 213047624b05083c8d64a39946a7d8fdc1a8494b4692c832a192168058268692 |
| data/raw/events/12416.json | 7702729875dd958980f9d2594d621eeed3b4ff62a0411e65ca7c2c13dd71417e |
| data/raw/events/12417.json | ede50979e79d34fd4f0bd472ce5d92c7eed9b1dd5b4e7c548a6c87ce9b6b3e57 |
| data/raw/events/12426.json | 7938251a84795644f27c3ce99df28dcbfa164d6aa1bad564473a9098976520e6 |
| data/raw/events/12432.json | 9a76aca4d5edeff49ab2ca87d9f4ce44a47463c1285740604c04542a2abd057f |
| data/raw/events/12442.json | 6f9caa2cd9e33cfdc9ba7f4f9e65518af2905c7144c1dc76139b5f54198469ef |
| data/raw/events/12443.json | 8b8b3e7faab662ad876d09b8ed68ba6441c66db2611476382358c5635df998e0 |
| data/raw/events/12444.json | 27578cd7b21e2c11425c8798fc835bf425a49ac9b2c37369bff9dc1996a0b6d5 |
| data/raw/events/12446.json | 018ae9f104bfcb14c9ffc2016e358a0fddf84b7cec01e2162cdbcd6fe2049808 |
| data/raw/events/12453.json | 12bcbb9bbe9e4bd406fdf66ddbdef67a6809bfb627231e5d7eb13d2889ab17fe |
| data/raw/events/12454.json | 01e3a6a5cc558d5f8097987681c9e2754b84fb99198ed8961f68a5b602fe2b68 |
| data/raw/events/12504.json | 33f6748d67e0968180dc57a26c15512381a4e52f074ca0fde1e598a30d5c3cd1 |
| data/raw/events/12506.json | 52335a22dfdb17e668739fc2b7a580c5ffb2e487a4a64bdf2e3b7a1703d14691 |
| data/raw/events/12515.json | 8262e7c5bc6b597d51ae4f8243098d0626069c85d36e14e774429924df16b230 |
| data/raw/events/12518.json | dc040d2f490d850c99e9f15f3fef483f4979630f5afa6494aabebb22e2121cda |
| data/raw/events/12519.json | 1c1bd70f7150496260e843690466125f385f328fe18d9be489bfb2a46a3dc7e1 |
| data/raw/events/12524.json | c8cd6f4df3a3a9589bfd66359d504f8dc790cebd5d92596b58be3315431798b8 |
| data/raw/events/12525.json | 886fe40fccb8c60ac0740bfe5d54f624961dbf0bdf9fbdc3312adc810027c46c |
| data/raw/events/12526.json | 34580de8b408577ac5264d13eb71eb8e9b9e35f9ce8a0e702ccaab7ec422b2d8 |
| data/raw/events/12550.json | 869f3b5aea80d30d8ed48281d3baec0f88e20da5d1e1d9e149e0a17e5cc77e87 |
| data/raw/events/12554.json | 401ee4f5bb57be7cbe02e0faac416c5744935973393dde0490d2d7011a1b5326 |
| data/raw/events/12566.json | b0d3dfecac98f6394ada4d27f4d1e2f27dcef3e246f4a68098760cf3f19787f4 |
| data/raw/events/12579.json | cdc627e05215cf7f60a1d291bd18a49eb31d36ae7735f85b17232c662f477650 |
| data/raw/events/12581.json | fa0d997c873977a695285a7655f26c00a466029169076a27aaa4f9cb0096036a |
| data/raw/events/12582.json | 526fcbc9fc27909d42842a592d5953252c4cac1c38a0a9203ea947f898d15ade |
| data/raw/events/12583.json | b8fe8f8e996cffa13c1b1164d2cdb27a5c0a16c138c061fbaff9076bfb6a23f7 |
| data/raw/events/12585.json | d7629ab1465ab5b30319ccb821cea3e937a5484c06e6e12d60d65fbabcff05ec |
| data/raw/events/12607.json | 7ffdc96da9d0e80e87d72a58d78e7736c640ae6388a05c6cb00b3da2c45a7bd4 |
| data/raw/events/12640.json | ecec6eb6c591907e962651d3817e6259e7b4a7687ac535430a3b6a1fab57bb39 |
| data/raw/events/12641.json | f13c9e61d739167c16b5b8ca63bbaee8e1c979f75137e07769fa2b62eebb24dd |
| data/raw/events/12644.json | 0e675c7e408028afb5be977763f0c02125bb2e9e8eb063ef887db3c20f6d5578 |
| data/raw/events/12657.json | 88832b7ca75d489dae2a95366f4d3f48502f09430d247539c1ab85e5a1a9cb22 |
| data/raw/events/12692.json | e5de472d30241662b67885691da13dc35b170f157af4878c93bc10acb13821f4 |
| data/raw/events/12694.json | bb5e6b5dda234bf36de657aad4a271b22680afc5a1cd0076b3b24b8f596b479f |
| data/raw/events/12699.json | 7256e8e6c6afc45b656641b40a5cc48f4cbafaf5703d900b21def735f12b3efc |
| data/raw/events/12702.json | c9c768b84cc84c514a31abdd1175ec213198667846c5db181aec1087e690028e |
| data/raw/events/12709.json | 5e16c456cba49885fbd5408392e33a5629f0a5d9d3488cf73df60f5b28eca600 |
| data/raw/events/12716.json | b74c1cb0cb946eb6946334b798e3553075e5cd8aa07d2463065494417505f2a7 |
| data/raw/events/12731.json | d939d80a36f99273b5b2d76101eb44dd7f953285d05cc0de7c2bcd05541f9255 |
| data/raw/events/12740.json | 36abce452f9bacb370964a441dc3217bc5c7bd1d8e6ed8c24a9acad5ff9055b7 |
| data/raw/events/12743.json | f7066d21dcbbb4c35c806e0d00c99381997297d31605f50920ab4d1766c764c5 |
| data/raw/events/12744.json | 095e4477aa14ed347c7f676e1114d7b973b1b8ea15cd491ac0be5aed57ab3d56 |
| data/raw/events/12745.json | c4e7eb8b863da04a70f87dc8ac5b310f0aff2d1c02e1baca00b4d97b3be44b35 |
| data/raw/events/12763.json | 9291c6870c9ed42eee54a2c82e03c8c0f550afc25abb7d511d8cd2d2bb3d4b0f |
| data/raw/events/12792.json | 12dd564ba78fed92ae14183585cf263d4569e9278ea5730493a54210ad71ebb0 |
| data/raw/events/12802.json | 9c4c247afc941a607b0362036891756a10dd4b13497282ae6d928b772576506f |
| data/raw/events/12815.json | 3b60935bf4e23f4c4715e5e003258ae7064089dd01f0cca537cd71b259434fa6 |
| data/raw/events/12821.json | 83af67a6d6ed7d5a949e11c1164ca79eb6a88d8bdf272a754c72aefc977a0f19 |
| data/raw/events/12828.json | edcd813ac5e7d12a91906c2c70e9a16db93064ab608a6648a6f4557ea421e605 |
| data/raw/events/12838.json | 915ef834453b64237c0102de7da21f696e108e37eb49ec605c31bcd741f8e43e |
| data/raw/events/12842.json | 52ece0dd9d1709930fd8d8e1a48f1f4d79753b684ef2df3069b36fbb3a7d3c25 |
| data/raw/events/12844.json | 7958d32bdf90f5fa998fd6224887be2a85c592aef5c2db755cc1b7746650cbbf |
| data/raw/events/12846.json | 37431cfd5dcc340cb72283bcfca52481f98be9f83cbda30b8334c44432cc857a |
| data/raw/events/12852.json | b8b58ce859ace1f9cbb2c5466256a96e8a4b7a3ac5251151724898768b5a18a3 |
| data/raw/events/12857.json | 1fc042d4d3a1027b74302c1230e6172f935a5c8d9d0200a63d0c4555e169cdd9 |
| data/raw/events/12859.json | a18a57893b569ff3e625723fb108ff50e0757af01baac818ef368f2f12dcb809 |
| data/raw/events/12867.json | 74e588e76781ae194a1df188cffe545dfa54e0dd100a10cfd25ab0551e69f37e |
| data/raw/events/12868.json | 219530f000e5005f795cef04d35b4067444b06bc8e54c8f18aee8a67364030c2 |
| data/raw/events/12870.json | d2dbfbecdd0ff895d90a1d949d54062ac396440a60f75b103354a4676272ef53 |
| data/raw/events/12872.json | 694413fff1a9819779b483a6b06217b97194e5c6d683d8df8eb794ce1de2112d |
| data/raw/events/12878.json | 6e0739818cdc09be3e4d12db2577aa1fab46f929e3c9f21964dfa020dcdcd598 |
| data/raw/events/12886.json | 82e5faff237828d094e635745291d17571709e67001cf44813cd8f7c75619e9b |
| data/raw/events/12902.json | c44acc535ced810fcba7572c8d7069f5e2d9a6f624fafe1b4e4e4ba8db8e7346 |
| data/raw/events/12911.json | c9a22fbba0b48601231b1105e8d286c62e07d472340a22d8c967ac16fbde27b4 |
| data/raw/events/12912.json | e168a8a20e4aea275f2ade9797214d5c9664ad2ad1b0f19c42f230c6537fb813 |
| data/raw/events/12913.json | dc2abce8a22ba9317ed8b09d9c7d9b62694a47ec658776ca3229bbb1e7de150f |
| data/raw/events/12953.json | 78fb21138b013a23194fb8ee2882aeb07a1d74e1db72939b57561efdd1deaff5 |
| data/raw/events/12957.json | 3857ec71b136a8fb54901c2e9cc6d41b01bcbf18a20c851da3349fab23909905 |
| data/raw/events/12958.json | ac4868f7a93ea73d9db317f2985f702fadf300aa225ac19c48f0ac666ee585e5 |
| data/raw/events/12972.json | 1c0c4c54f6e534ea727a346653d23cea55e1e568b21cc57a736baf2f762f9cf7 |
| data/raw/events/12977.json | 1f8a73edaf4abcdec3da1a23df618e01a09584547ec7eb3eed0dd186d09baf72 |
| data/raw/events/12980.json | 3b3b81a44d153a5ff1699aafd86334b1805a339a5c43c853f43030ed3b37b5f8 |
| data/raw/events/12986.json | 31388fc458fae6739beabb259fc7bd5d263d474dab77949711cf14ceb6495cbd |
| data/raw/events/13002.json | 425d7d28c0645ad39a32f1b65500f4afad3b5cc77c5a5c3ada9891733c1ee436 |
| data/raw/events/13005.json | 130a34e4b4e5b32d3e0069d31793517235ad014d6c88b7dbd0cfa6607cd1083b |
| data/raw/events/13022.json | d8eac85c4c02e5b0842e816f723b27f67e36837ef44dccabd82973730a8f3c46 |
| data/raw/events/13042.json | cafc087602e25704a79851fdc00757737a8be5b6a1d845d659f629e6b67604b8 |
| data/raw/events/13057.json | 271e785b8dc71c3c4910d6b1f89c86f24fbb4d15cb0279e31b647a609d200465 |
| data/raw/events/13062.json | d64d784ea9d4e5a4bc3a1662229d7d12fa6419dc60848e338a0e60f269c8f4a8 |
| data/raw/events/13069.json | d9024b8402a2182b760f1d85346b6c38bd80a53f60c93ae3a56ebee64f3d64c4 |
| data/raw/events/13081.json | 025e03aa87035ed25e5e3d120f29b964a7a12b1d9f199aeac3d69dee6acc63cc |
| data/raw/events/13101.json | 4929bc021496c6f071d4b063aec55bb675836145aae972f7af50856adfd71498 |
| data/raw/events/13111.json | dd2a536152a335cd539386f24ef5bd878b8b8597e8992a943d538986f66b9a60 |
| data/raw/events/13148.json | e234b474b70793b98bd859a8493c091afa1bdc2254e8c5725bf56fc20c54bce2 |
| data/raw/events/13151.json | 53f75a5938e7a38733e39a7e9a1f6c235c42fafa7defbb9a39070de60d5653aa |
| data/raw/events/13154.json | 291555852e83e0e0ad54f56934e1ee936907eb4c443c579358933d7c70d3bfd6 |
| data/raw/events/13155.json | cf9272dcaf62744d4ee58b28a9a478624901de4ad15f899e45ad21765eaee6d8 |
| data/raw/events/13161.json | 03b386b16601df25d655ff4d21112114d1a334645578cc79eeaf11881cddb959 |
| data/raw/events/13162.json | 3fbc88e442707ecf6e9a567f12567aebb1db67a565366271aceed12c363bf81a |
| data/raw/events/13163.json | 9138815288cb83511cd0939fdeee034f2db20074b13bf681c4d85b67d701137d |
| data/raw/events/13202.json | a309611d677f2f82bd0f81ab1d76e264054aec338f50b7229b1bf17043f3e48d |
| data/raw/events/13224.json | c70de8c7577cfa3aaa31461e903069bcc8a082d0266efbb67ba0904c76c78d6b |
| data/raw/events/13242.json | b8cc96079fdfad2358e235e59df15007b3dc0a6378e1be507bdec336d4c30321 |
| data/raw/events/13243.json | 67c295502303c2569fdb60ae514d97ea8a15b1d36405298274bc86d6f3529958 |
| data/raw/events/13247.json | 24b5e4867b46d3916981ad9e860fc7812b7797eda748d8e72e8dd34eadd138dc |
| data/raw/events/13260.json | c24a918de14f0cbb9bb51198e1d9833431211bde8467c1e17830f7c58b28289a |
| data/raw/events/13305.json | fdabbbfdfe5e08a897776c2dec1c492447c6f68c5aef66766bf6b880733936e7 |
| data/raw/events/13317.json | 4f913845aa8b0b91260bc8a91c596fab571039b4f70dd2a85e40e2ae23316956 |
| data/raw/events/13319.json | 2db495fe9bf1d9721ba37e81786315cdc69b6c13f2c247fb19668ca8ccf52ca6 |
| data/raw/events/13344.json | b2255ccf355bceb8039e90b9e5b00f6450e0ce098ce242c4a7dcbe382d9645c4 |
| data/raw/events/13385.json | 04b26965c504ab87847337a1fa6227dd34cba344c468a83109189f56958a05f0 |
| data/raw/events/13396.json | afd8385c1929e6d09a0c19a2c211bf02d7ef681f500b95588f3dc38b3ab02501 |
| data/raw/events/13397.json | c258d2f6333cd86bce9e15a485e7b4eb443eabae9c95e2d32918e74baf6d83e6 |
| data/raw/events/13410.json | 9911473388d8bde72bca7c190c478f647753895de12db52e57607db7b4725caf |
| data/raw/events/13425.json | 38415361c0bd9dd5d4979819a92841bbc98ba48cf8dd0807f09fd228b46d0828 |
| data/raw/events/13426.json | 486b6bc73090d7f4f71b173e03fc8550c4d9fbd1ffd5942e367fceb65979bdc0 |
| data/raw/events/13435.json | 3e265b702a808a70ed1c2e6f7139bd9241d89003ac6f5f70d9d89f26340f0e76 |
| data/raw/events/13441.json | 0b822e4c7753cbd6d349962e3d2a0547855f2303d56b5143070c57276ea558e3 |
| data/raw/events/13473.json | 28de2c266e8263b3dc6e7ec84dc15dcac75942561d90b7c1b52f02d3ff8f16af |
| data/raw/events/13476.json | 612ed4b932c98c04d86ccf87ddf144ab596d96eb65f83019b315973c29e747c7 |
| data/raw/events/13496.json | 9aa1e76a5f40ec5ae591e39ebb8ab5a8c11062bb1580924c1f190fd318925bd4 |
| data/raw/events/13497.json | 4eaf66fba3528d90b85fdc6174354cad09125ee0e910cab8ed05ba865b13dd3f |
| data/raw/events/13516.json | cf2a6b7b021d85224f44037c8e50ceaee37c9e6521db4632475b1fc5a5dd6f9f |
| data/raw/events/13584.json | a0482ad882d6cf254095ea7b214c519871a5af8ea2666bc7886b7299a5b39a9f |
| data/raw/events/13601.json | 614dacb5e92bf2b530f17cec872ad504de97ce91e43e3aa3294bcb6b369e2c17 |
| data/raw/events/13633.json | 0238f482622d37ce617b1ccc39aafaabc723628084df3a47020b3c91c6c5c45b |
| data/raw/events/13661.json | 525de0c98ec2ca6d71c4d927c872e6111b3b7a04134d3d4119c0fa8cdce761a8 |
| data/raw/events/13690.json | 0045f8e6232050066798b096c02e9583b5e915ef8c52fb4506f5ccb732253543 |
| data/raw/events/13702.json | e9185742ec5cc0d8730b255ddbef6bf95a606c1922587809bece56cd6bac0013 |
| data/raw/events/13853.json | ffc4b97cc77a3ccc85425f0a48fbfa778574f3e4925062382f21c30519a08670 |
| data/raw/events/13874.json | 28595cdfb39ceb67535c481362aed907410d61ee9959be816b087420331d6df1 |
| data/raw/events/13913.json | b743122381478e9fd0a0f5e19bfce5948ff5a105abe3fc18db9a62502431a00b |
| data/raw/events/13915.json | df9e5fc574fc872d87a9155c4762818c38ea212b5f221b7994ef439451222a0c |
| data/raw/events/13923.json | 0620754d620bfce90f9db2ac7ddc94a6bbb0fd0a1935d2259cd391f035d315df |
| data/raw/events/13970.json | da2ce801411265585ca56850777383ca47500e4657113043c423f62be250f434 |
| data/raw/events/14155.json | 7dbdb39e1ae9af84c4c6a9489ca4d726cc947e4ec2737bcd408e936c1752f1c8 |
| data/raw/events/14275.json | 4d98a4640212e9ad60f5b4ac71f5d7ae8251f531fc893aea314eb0b3b11b3b90 |
| data/raw/events/14297.json | f5a8aee1be679e16cd20bafa1b690f8616ae9ca7c6e37f19076a62451d38417e |
| data/raw/events/14320.json | 5efc98def65e449b0b4b9138b67bda837bbc787fb7bd04ee0cadba744f6be83e |
| data/raw/events/14321.json | ad83e0991bc49431a78ca375e694be0a70dd3df7967a256997428c2d47b0579b |
| data/raw/events/14324.json | 60ebcc6b1a2bb1dc417a50836a508cb06e5483ca2dde95b55f418a82b25d75af |
| data/raw/events/14350.json | 359c919c251688ccb30b9fc409483e164bacdfef2715c6dd35b97a57d883344c |
| data/raw/events/14413.json | 24aee9e82aa4b003d6c5d384dfefd85853a2101a5c4997ecbd8717d8fc7ca74c |
| data/raw/events/14454.json | 333e145d63b019924f0c7316b0161290e2172d301e9f05768a0defdf3001102d |
| data/raw/events/14460.json | ad744938d72f15396f8222e43a9e8b5789501869a6a717eeb3ce9afe69a2b51c |
| data/raw/events/14461.json | aa325e201eb184924dd9561ca7ed7bfe1e9ae606ee43e1c617a62963f99cbc18 |
| data/raw/events/14609.json | 74422fe786df48282a6771e81ec1a8dd168947b44b5472714b87497679949cf8 |
| data/raw/events/14622.json | 2b75e992bb471ba2e0f09de581341fbcf51774c3419aaf6a37546570a990e945 |
| data/raw/events/14704.json | 9584f02907c3217aef5e5ba6ffa8c3d67424557101246334fc6a0aac9a0430d4 |
| data/raw/events/14709.json | 6a3ae99820cc9e33e10311b5028ff652eac5d495a5c6b162dbbb4e890d259c63 |
| data/raw/events/14918.json | 69298e083632a8cc7c11f94d951ec5cf3773785ecdb5a076aea063e612bd650f |
| data/raw/events/14925.json | 47dc23507276f6277a93a8e1cb6f04ee32a68fa7a62ebd94165928f0b1e4dd85 |
| data/raw/events/14943.json | 5cf8cdd74f757fe097faab6c0ea24d668526644579045c64ac65fe2329451755 |
| data/raw/events/15005.json | 48601d23179d9b51fdc96b5f1bdcd256f02a1c7c5aa6a680217672149d40cdab |
| data/raw/events/15129.json | 43b7f05c09453cbbd51474164a20582b08c486f0ba12d5f83797d2c06c708f66 |
| data/raw/events/15216.json | 993828eda362a3fae913adb7be17e615aa66188a1ebfad3423e1f6f7ddf6b790 |
| data/raw/events/15326.json | 7c214213866d71395abc0ca0f23cc28a6de6977130227f41e909396c3b9754a6 |
| data/raw/events/15411.json | 74aa2b2c958a1c1751dba49677ced39ee16e2e22b5efc31efd6c09f9f40a960c |
| data/raw/events/15449.json | 45bdd90c9851aacc39b2967e35a3ad34d4163b61a06dcc93d957cc78b045a6db |
| data/raw/events/15458.json | b94e88905003171e053ca0065937cb2a80a763490760f6e5f7a3bc69de4c7f5a |
| data/raw/events/15637.json | 29456630b795d953bd0e5174dc03468cd7383e3d0fd2e7af27bb2c8df4936e27 |
| data/raw/events/15816.json | 5d58bbeb4a09f7d582e3b19e9b64f423055ed303b381cb32530b270bb180797c |
| data/raw/events/15921.json | 5a7cb2a3de352a074cb27cc3c04f75a90cdd6fad7c89522232da0ba5b42aceb8 |
| data/raw/events/15933.json | 17c565ac0f2c72dae6b707e67163032ba480fe980a04fc10ac57f7251abf4cd0 |
| data/raw/events/16003.json | 0612bdc27e8a710a6252217ae9869cb58aa602693f1d5adad53f99ac38e6e9f7 |
| data/raw/events/16004.json | ed1d3ad173dfce761bcf11dd843a5a6b93eaf485a502db6bf3673a29fe0f1076 |
| data/raw/events/16005.json | f13817693489346a4f8422bebebdfa330737820cfaa2be30402d758824eeb820 |
| data/raw/events/16129.json | e331bbc83531e2bdb43bd43a4d3022b7f14606f4ac537958cd44c4492a4d1136 |
| data/raw/events/16133.json | 19e3ee11425e1306d2d4223d19d54b8ca2596ae0204fedf6539eb7d6bdedd31e |
| data/raw/events/16139.json | a7228b72475ef2a5613fd8d4d1a2b793a72cab386df991032c8f77253589d479 |
| data/raw/events/16354.json | c4c6ecb7d96bbcded1e5787128e18478d002be0dde732b904494fdf4bd643642 |
| data/raw/events/16389.json | eeb35808c590d504527c9d08a8badfb069e2f7d552bce80e63837266ed6a04fa |
| data/raw/events/16398.json | 7b33f311ee9604265eced3fb0c44492710721a166ae5f5214128616a30662b92 |
| data/raw/events/16657.json | d78cdae3235f48d362c49ddf00c2339a3882d0e5e6bfa19fecf75c041f6f32a7 |
| data/raw/events/16697.json | ad3da124fdb9c5536236698d6109f245f6eccae493f77b693c3e880f2ced9b57 |
| data/raw/events/16729.json | 09f9c0004a1e465f86730067531355615bb4647c2e8837cf537040aafb9042fe |
| data/raw/events/16732.json | 6bf0d42698cd0e26d8beda2ec7a3ae3cc518a99ebb0d35d9f636d154d7e067fd |
| data/raw/events/16841.json | 4ea3bffcbc903d7a934e873584faf67242135723c08ce9fde202545644a575cc |
| data/raw/events/17119.json | 81aaf67782d75836241b5da7d4e50cf187a525b23107f24c4ed8ff133afadadd |
| data/raw/events/17126.json | 0f6a1b51b78867610148aaad21703540ed015954a95a0d22feeac786eced0bea |
| data/raw/events/17612.json | b11ff83b81662e291081444bf22ce1c1b62af4cf5b1510b86af227f8bf90e7b9 |
| data/raw/events/17840.json | fac772e1f9d8541405cb4b6799e66ef1955b8004c89f83f15382df26a8c35f10 |
| data/raw/events/17888.json | 940723d28b11ec377e433bbe4fafd8e41d955fbc8a580e447ead47732d32eab5 |

## Component

Cùng 257 issue test.

| Mô hình | Macro-F1 | Accuracy | Needs human | Macro-F1 phần tự tin | Coverage | API p50 (ms) | API p95 (ms) | Trung bình cục bộ (ms/issue) | Prompt tokens | Completion tokens | Chi phí thực trả (USD) | Chi phí ước tính nếu trả phí (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Majority | 0.056 | 0.245 | 0.0% | 0.056 | 100.0% | — | — | 0.002 | 0 | 0 | $0.000000 | — |
| TF-IDF + LR | 0.771 | 0.809 | 0.0% | 0.771 | 100.0% | — | — | 0.409 | 0 | 0 | $0.000000 | — |
| LLM (openai/gpt-oss-20b) | 0.867 | 0.891 | 0.0% | 0.867 | 100.0% | 1587.423 | 9244.290 | — | 395451 | 21196 | $0.000000 | $0.036018 |

Latency API và token tính trên các lượt HTTP ghi nhận trong lần đánh giá, kể cả retry. Các baseline cục bộ luôn đưa ra dự đoán.

## Độ nhạy theo nguồn nhãn người gắn

Tập con test mà mọi nhãn `feature:*` hiện tại đều có event `labeled` cuối từ actor xác nhận không phải bot: 242/257 issue.

| Mô hình | Macro-F1 | Accuracy |
| --- | --- | --- |
| TF-IDF + LR | 0.782 | 0.826 |
| LLM | 0.859 | 0.888 |

## Misfiled

Tập đánh giá misfiled khác nhau. TF-IDF dùng toàn bộ issue test có nhãn misfiled. LLM dùng các issue có nhãn misfiled trong tập test component.

| Mô hình | Mẫu có nhãn thật | Dương thật | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- |
| TF-IDF + LR | 520 | 17 | 0.057 | 0.412 | 0.101 |
| LLM | 237 | 10 | 0.111 | 0.300 | 0.162 |
