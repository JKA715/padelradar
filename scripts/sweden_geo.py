"""Swedish geography lookup: cities, suburbs, postal codes -> (city, region, lat, lng)."""

import re
from typing import Optional, Tuple

# Canonical 21 Swedish regions (län) with representative center coordinates
REGIONS = {
    "Stockholm": (59.3293, 18.0686),
    "Uppsala": (59.8586, 17.6389),
    "Södermanland": (59.0336, 16.7519),
    "Östergötland": (58.4108, 15.6214),
    "Jönköping": (57.7826, 14.1618),
    "Kronoberg": (56.8790, 14.8059),
    "Kalmar": (56.6634, 16.3568),
    "Gotland": (57.6348, 18.2948),
    "Blekinge": (56.1612, 15.5869),
    "Skåne": (55.9903, 13.5958),
    "Halland": (56.6745, 12.8578),
    "Västra Götaland": (57.7089, 11.9746),
    "Värmland": (59.3793, 13.5036),
    "Örebro": (59.2753, 15.2134),
    "Västmanland": (59.6099, 16.5448),
    "Dalarna": (60.6065, 15.6355),
    "Gävleborg": (60.6749, 17.1413),
    "Västernorrland": (62.3908, 17.3069),
    "Jämtland": (63.1792, 14.6357),
    "Västerbotten": (63.8258, 20.2630),
    "Norrbotten": (65.5848, 22.1567),
}

# (canonical_city, region, lat, lng)
_CITY_ROWS = [
    # Stockholm
    ("Stockholm", "Stockholm", 59.3293, 18.0686),
    ("Solna", "Stockholm", 59.3600, 18.0009),
    ("Sundbyberg", "Stockholm", 59.3613, 17.9711),
    ("Nacka", "Stockholm", 59.3105, 18.1636),
    ("Saltsjö-Boo", "Stockholm", 59.3228, 18.2572),
    ("Saltsjöbaden", "Stockholm", 59.2825, 18.3036),
    ("Täby", "Stockholm", 59.4439, 18.0687),
    ("Danderyd", "Stockholm", 59.4056, 18.0468),
    ("Lidingö", "Stockholm", 59.3667, 18.1333),
    ("Sollentuna", "Stockholm", 59.4280, 17.9509),
    ("Järfälla", "Stockholm", 59.4239, 17.8350),
    ("Jakobsberg", "Stockholm", 59.4227, 17.8327),
    ("Barkarby", "Stockholm", 59.4106, 17.8617),
    ("Bromma", "Stockholm", 59.3389, 17.9397),
    ("Kista", "Stockholm", 59.4032, 17.9448),
    ("Spånga", "Stockholm", 59.3822, 17.8992),
    ("Hässelby", "Stockholm", 59.3688, 17.8336),
    ("Vällingby", "Stockholm", 59.3627, 17.8719),
    ("Huddinge", "Stockholm", 59.2371, 17.9819),
    ("Haninge", "Stockholm", 59.1674, 18.1449),
    ("Handen", "Stockholm", 59.1678, 18.1370),
    ("Tyresö", "Stockholm", 59.2422, 18.2294),
    ("Värmdö", "Stockholm", 59.3259, 18.3886),
    ("Gustavsberg", "Stockholm", 59.3266, 18.3895),
    ("Upplands Väsby", "Stockholm", 59.5184, 17.9113),
    ("Upplands-Bro", "Stockholm", 59.5131, 17.6383),
    ("Kungsängen", "Stockholm", 59.4775, 17.7525),
    ("Sigtuna", "Stockholm", 59.6174, 17.7235),
    ("Märsta", "Stockholm", 59.6203, 17.8548),
    ("Arlanda", "Stockholm", 59.6498, 17.9238),
    ("Vallentuna", "Stockholm", 59.5344, 18.0776),
    ("Åkersberga", "Stockholm", 59.4793, 18.3016),
    ("Österåker", "Stockholm", 59.4833, 18.3000),
    ("Vaxholm", "Stockholm", 59.4033, 18.3522),
    ("Norrtälje", "Stockholm", 59.7580, 18.7050),
    ("Södertälje", "Stockholm", 59.1955, 17.6252),
    ("Botkyrka", "Stockholm", 59.2000, 17.8333),
    ("Tumba", "Stockholm", 59.1986, 17.8332),
    ("Salem", "Stockholm", 59.2017, 17.7689),
    ("Ekerö", "Stockholm", 59.2907, 17.8130),
    ("Nynäshamn", "Stockholm", 58.9034, 17.9465),
    ("Nykvarn", "Stockholm", 59.1770, 17.4342),
    ("Älvsjö", "Stockholm", 59.2784, 18.0101),
    ("Farsta", "Stockholm", 59.2432, 18.0934),
    ("Enskede", "Stockholm", 59.2869, 18.0736),
    ("Hägersten", "Stockholm", 59.3025, 17.9922),
    ("Johanneshov", "Stockholm", 59.2944, 18.0833),
    ("Årsta", "Stockholm", 59.2974, 18.0493),
    ("Skärholmen", "Stockholm", 59.2772, 17.9069),
    ("Frihamnen", "Stockholm", 59.3422, 18.1167),
    ("Rosersberg", "Stockholm", 59.5833, 17.8833),
    ("Vega", "Stockholm", 59.1886, 18.1333),

    # Uppsala
    ("Uppsala", "Uppsala", 59.8586, 17.6389),
    ("Enköping", "Uppsala", 59.6361, 17.0777),
    ("Bålsta", "Uppsala", 59.5667, 17.5333),
    ("Håbo", "Uppsala", 59.5667, 17.5333),
    ("Knivsta", "Uppsala", 59.7263, 17.7867),
    ("Tierp", "Uppsala", 60.3446, 17.5133),
    ("Östhammar", "Uppsala", 60.2589, 18.3736),
    ("Älvkarleby", "Uppsala", 60.5675, 17.4481),
    ("Heby", "Uppsala", 59.9394, 16.8617),
    ("Storvreta", "Uppsala", 59.9617, 17.7064),

    # Södermanland
    ("Eskilstuna", "Södermanland", 59.3712, 16.5098),
    ("Nyköping", "Södermanland", 58.7530, 17.0079),
    ("Katrineholm", "Södermanland", 58.9959, 16.2072),
    ("Strängnäs", "Södermanland", 59.3774, 17.0312),
    ("Oxelösund", "Södermanland", 58.6706, 17.1014),
    ("Flen", "Södermanland", 59.0583, 16.5881),
    ("Trosa", "Södermanland", 58.8950, 17.5478),
    ("Gnesta", "Södermanland", 59.0481, 17.3119),
    ("Mariefred", "Södermanland", 59.2603, 17.2244),
    ("Vingåker", "Södermanland", 59.0442, 15.8719),
    ("Torshälla", "Södermanland", 59.4239, 16.4675),

    # Östergötland
    ("Linköping", "Östergötland", 58.4108, 15.6214),
    ("Norrköping", "Östergötland", 58.5877, 16.1924),
    ("Lindö", "Östergötland", 58.6156, 16.2650),
    ("Motala", "Östergötland", 58.5371, 15.0365),
    ("Mjölby", "Östergötland", 58.3259, 15.1237),
    ("Finspång", "Östergötland", 58.7061, 15.7681),
    ("Söderköping", "Östergötland", 58.4806, 16.3228),
    ("Åtvidaberg", "Östergötland", 58.2022, 15.9981),
    ("Vadstena", "Östergötland", 58.4486, 14.8897),
    ("Kisa", "Östergötland", 57.9886, 15.6306),
    ("Valdemarsvik", "Östergötland", 58.2036, 16.6014),
    ("Boxholm", "Östergötland", 58.1969, 15.0539),

    # Jönköping
    ("Jönköping", "Jönköping", 57.7826, 14.1618),
    ("Huskvarna", "Jönköping", 57.7889, 14.2750),
    ("Värnamo", "Jönköping", 57.1860, 14.0400),
    ("Nässjö", "Jönköping", 57.6531, 14.6967),
    ("Tranås", "Jönköping", 58.0358, 14.9764),
    ("Vetlanda", "Jönköping", 57.4289, 15.0775),
    ("Gislaved", "Jönköping", 57.3044, 13.5411),
    ("Eksjö", "Jönköping", 57.6672, 14.9711),
    ("Sävsjö", "Jönköping", 57.4008, 14.6667),
    ("Vaggeryd", "Jönköping", 57.4981, 14.1469),
    ("Gnosjö", "Jönköping", 57.3569, 13.7364),
    ("Habo", "Jönköping", 57.9094, 14.0728),
    ("Mullsjö", "Jönköping", 57.9158, 13.8806),
    ("Anderstorp", "Jönköping", 57.2833, 13.6333),
    ("Bankeryd", "Jönköping", 57.8617, 14.1292),

    # Kronoberg
    ("Växjö", "Kronoberg", 56.8790, 14.8059),
    ("Ljungby", "Kronoberg", 56.8330, 13.9408),
    ("Älmhult", "Kronoberg", 56.5514, 14.1381),
    ("Alvesta", "Kronoberg", 56.8992, 14.5558),
    ("Markaryd", "Kronoberg", 56.4614, 13.5964),
    ("Tingsryd", "Kronoberg", 56.5250, 14.9781),
    ("Lessebo", "Kronoberg", 56.7500, 15.2667),
    ("Klavreström", "Kronoberg", 57.1369, 15.1558),
    ("Uppvidinge", "Kronoberg", 57.1667, 15.3333),

    # Kalmar
    ("Kalmar", "Kalmar", 56.6634, 16.3568),
    ("Västervik", "Kalmar", 57.7584, 16.6373),
    ("Oskarshamn", "Kalmar", 57.2657, 16.4474),
    ("Nybro", "Kalmar", 56.7446, 15.9071),
    ("Vimmerby", "Kalmar", 57.6660, 15.8552),
    ("Mönsterås", "Kalmar", 57.0414, 16.4436),
    ("Färjestaden", "Kalmar", 56.6494, 16.4683),
    ("Borgholm", "Kalmar", 56.8792, 16.6561),
    ("Öland", "Kalmar", 56.6667, 16.5833),
    ("Hultsfred", "Kalmar", 57.4886, 15.8428),
    ("Emmaboda", "Kalmar", 56.6331, 15.5353),
    ("Torsås", "Kalmar", 56.4133, 15.9986),
    ("Mörbylånga", "Kalmar", 56.5250, 16.3783),

    # Gotland
    ("Visby", "Gotland", 57.6348, 18.2948),
    ("Gotland", "Gotland", 57.5345, 18.2926),
    ("Hemse", "Gotland", 57.2333, 18.3728),
    ("Slite", "Gotland", 57.7058, 18.8033),

    # Blekinge
    ("Karlskrona", "Blekinge", 56.1612, 15.5869),
    ("Karlshamn", "Blekinge", 56.1703, 14.8631),
    ("Ronneby", "Blekinge", 56.2100, 15.2760),
    ("Sölvesborg", "Blekinge", 56.0513, 14.5858),
    ("Olofström", "Blekinge", 56.2772, 14.5278),

    # Skåne
    ("Malmö", "Skåne", 55.6050, 13.0038),
    ("Helsingborg", "Skåne", 56.0465, 12.6945),
    ("Lund", "Skåne", 55.7047, 13.1910),
    ("Kristianstad", "Skåne", 56.0294, 14.1567),
    ("Åhus", "Skåne", 55.9242, 14.2942),
    ("Landskrona", "Skåne", 55.8703, 12.8301),
    ("Trelleborg", "Skåne", 55.3760, 13.1574),
    ("Ängelholm", "Skåne", 56.2428, 12.8622),
    ("Hässleholm", "Skåne", 56.1589, 13.7668),
    ("Ystad", "Skåne", 55.4295, 13.8200),
    ("Eslöv", "Skåne", 55.8391, 13.3039),
    ("Staffanstorp", "Skåne", 55.6431, 13.2064),
    ("Lomma", "Skåne", 55.6725, 13.0681),
    ("Kävlinge", "Skåne", 55.7942, 13.1103),
    ("Löddeköpinge", "Skåne", 55.7625, 13.0169),
    ("Vellinge", "Skåne", 55.4706, 13.0197),
    ("Höllviken", "Skåne", 55.4119, 12.9506),
    ("Svedala", "Skåne", 55.5103, 13.2356),
    ("Höganäs", "Skåne", 56.2006, 12.5553),
    ("Båstad", "Skåne", 56.4339, 12.8358),
    ("Simrishamn", "Skåne", 55.5567, 14.3500),
    ("Bromölla", "Skåne", 56.0744, 14.4722),
    ("Sjöbo", "Skåne", 55.6331, 13.7028),
    ("Hörby", "Skåne", 55.8511, 13.6628),
    ("Höör", "Skåne", 55.9347, 13.5394),
    ("Klippan", "Skåne", 56.1353, 13.1289),
    ("Åstorp", "Skåne", 56.1342, 12.9447),
    ("Bjuv", "Skåne", 56.0869, 12.9158),
    ("Osby", "Skåne", 56.3814, 13.9928),
    ("Tomelilla", "Skåne", 55.5442, 13.9553),
    ("Skurup", "Skåne", 55.4792, 13.5019),
    ("Burlöv", "Skåne", 55.6350, 13.0731),
    ("Arlöv", "Skåne", 55.6353, 13.0731),
    ("Limhamn", "Skåne", 55.5819, 12.9275),
    ("Oxie", "Skåne", 55.5425, 13.0992),
    ("Svalöv", "Skåne", 55.9131, 13.1039),
    ("Örkelljunga", "Skåne", 56.2836, 13.2781),
    ("Perstorp", "Skåne", 56.1389, 13.3944),
    ("Vinslöv", "Skåne", 56.1047, 13.9169),
    ("Skanör", "Skåne", 55.4175, 12.8475),

    # Halland
    ("Halmstad", "Halland", 56.6745, 12.8578),
    ("Varberg", "Halland", 57.1071, 12.2521),
    ("Kungsbacka", "Halland", 57.4875, 12.0762),
    ("Falkenberg", "Halland", 56.9055, 12.4912),
    ("Laholm", "Halland", 56.5122, 13.0439),
    ("Hyltebruk", "Halland", 56.9994, 13.2414),
    ("Onsala", "Halland", 57.4242, 12.0256),

    # Västra Götaland
    ("Göteborg", "Västra Götaland", 57.7089, 11.9746),
    ("Mölndal", "Västra Götaland", 57.6554, 12.0138),
    ("Partille", "Västra Götaland", 57.7394, 12.1064),
    ("Kungälv", "Västra Götaland", 57.8700, 11.9800),
    ("Lerum", "Västra Götaland", 57.7706, 12.2692),
    ("Alingsås", "Västra Götaland", 57.9300, 12.5362),
    ("Borås", "Västra Götaland", 57.7210, 12.9401),
    ("Trollhättan", "Västra Götaland", 58.2837, 12.2886),
    ("Uddevalla", "Västra Götaland", 58.3498, 11.9381),
    ("Vänersborg", "Västra Götaland", 58.3807, 12.3234),
    ("Skövde", "Västra Götaland", 58.3903, 13.8461),
    ("Lidköping", "Västra Götaland", 58.5052, 13.1577),
    ("Skara", "Västra Götaland", 58.3860, 13.4384),
    ("Mariestad", "Västra Götaland", 58.7097, 13.8237),
    ("Falköping", "Västra Götaland", 58.1736, 13.5508),
    ("Stenungsund", "Västra Götaland", 58.0706, 11.8181),
    ("Ljungskile", "Västra Götaland", 58.2233, 11.9219),
    ("Härryda", "Västra Götaland", 57.6667, 12.3667),
    ("Mölnlycke", "Västra Götaland", 57.6589, 12.1181),
    ("Landvetter", "Västra Götaland", 57.6889, 12.2125),
    ("Ale", "Västra Götaland", 57.9333, 12.1333),
    ("Nödinge", "Västra Götaland", 57.8936, 12.0494),
    ("Kinna", "Västra Götaland", 57.5072, 12.6947),
    ("Ulricehamn", "Västra Götaland", 57.7917, 13.4139),
    ("Åmål", "Västra Götaland", 59.0511, 12.7050),
    ("Mellerud", "Västra Götaland", 58.7000, 12.4569),
    ("Lysekil", "Västra Götaland", 58.2742, 11.4356),
    ("Strömstad", "Västra Götaland", 58.9383, 11.1792),
    ("Tidaholm", "Västra Götaland", 58.1806, 13.9583),
    ("Hjo", "Västra Götaland", 58.3017, 14.2875),
    ("Tibro", "Västra Götaland", 58.4167, 14.1667),
    ("Vara", "Västra Götaland", 58.2625, 12.9531),
    ("Götene", "Västra Götaland", 58.5269, 13.4944),
    ("Lundsbrunn", "Västra Götaland", 58.4744, 13.4500),
    ("Axvall", "Västra Götaland", 58.3886, 13.5750),
    ("Tjörn", "Västra Götaland", 58.0000, 11.6333),
    ("Orust", "Västra Götaland", 58.1833, 11.6500),
    ("Torslanda", "Västra Götaland", 57.7219, 11.7736),
    ("Hisings Backa", "Västra Götaland", 57.7475, 11.9958),
    ("Hisings Kärra", "Västra Götaland", 57.7931, 11.9839),
    ("Askim", "Västra Götaland", 57.6300, 11.9300),
    ("Västra Frölunda", "Västra Götaland", 57.6531, 11.9117),
    ("Billdal", "Västra Götaland", 57.5681, 11.9369),
    ("Öckerö", "Västra Götaland", 57.7106, 11.6486),
    ("Herrljunga", "Västra Götaland", 58.0781, 13.0258),
    ("Vårgårda", "Västra Götaland", 58.0342, 12.8086),
    ("Tranemo", "Västra Götaland", 57.4864, 13.3497),
    ("Svenljunga", "Västra Götaland", 57.4964, 13.1119),
    ("Bollebygd", "Västra Götaland", 57.6694, 12.5719),
    ("Tanum", "Västra Götaland", 58.7236, 11.3264),

    # Värmland
    ("Karlstad", "Värmland", 59.3793, 13.5036),
    ("Kristinehamn", "Värmland", 59.3101, 14.1089),
    ("Arvika", "Värmland", 59.6553, 12.5852),
    ("Säffle", "Värmland", 59.1327, 12.9277),
    ("Sunne", "Värmland", 59.8375, 13.1431),
    ("Torsby", "Värmland", 60.1353, 13.0086),
    ("Filipstad", "Värmland", 59.7125, 14.1683),
    ("Hagfors", "Värmland", 60.0344, 13.6947),
    ("Kil", "Värmland", 59.5056, 13.3175),
    ("Forshaga", "Värmland", 59.5278, 13.4794),
    ("Hammarö", "Värmland", 59.3292, 13.5167),
    ("Grums", "Värmland", 59.3519, 13.1111),
    ("Årjäng", "Värmland", 59.3925, 12.1333),
    ("Charlottenberg", "Värmland", 59.8839, 12.3039),

    # Örebro
    ("Örebro", "Örebro", 59.2753, 15.2134),
    ("Karlskoga", "Örebro", 59.3267, 14.5239),
    ("Kumla", "Örebro", 59.1277, 15.1434),
    ("Lindesberg", "Örebro", 59.5919, 15.2286),
    ("Hallsberg", "Örebro", 59.0669, 15.1097),
    ("Nora", "Örebro", 59.5192, 15.0403),
    ("Degerfors", "Örebro", 59.2367, 14.4328),
    ("Askersund", "Örebro", 58.8797, 14.9022),
    ("Laxå", "Örebro", 58.9889, 14.6169),
    ("Hällefors", "Örebro", 59.7836, 14.5219),

    # Västmanland
    ("Västerås", "Västmanland", 59.6099, 16.5448),
    ("Köping", "Västmanland", 59.5141, 15.9926),
    ("Sala", "Västmanland", 59.9199, 16.6066),
    ("Fagersta", "Västmanland", 60.0044, 15.7928),
    ("Arboga", "Västmanland", 59.3937, 15.8382),
    ("Hallstahammar", "Västmanland", 59.6139, 16.2289),
    ("Surahammar", "Västmanland", 59.7089, 16.2256),
    ("Kungsör", "Västmanland", 59.4225, 16.0964),
    ("Norberg", "Västmanland", 60.0650, 15.9239),

    # Dalarna
    ("Falun", "Dalarna", 60.6065, 15.6355),
    ("Borlänge", "Dalarna", 60.4858, 15.4371),
    ("Avesta", "Dalarna", 60.1453, 16.1683),
    ("Ludvika", "Dalarna", 60.1496, 15.1878),
    ("Mora", "Dalarna", 61.0070, 14.5432),
    ("Leksand", "Dalarna", 60.7303, 14.9997),
    ("Rättvik", "Dalarna", 60.8861, 15.1194),
    ("Hedemora", "Dalarna", 60.2797, 15.9886),
    ("Säter", "Dalarna", 60.3478, 15.7506),
    ("Smedjebacken", "Dalarna", 60.1419, 15.4142),
    ("Malung", "Dalarna", 60.6850, 13.7208),
    ("Orsa", "Dalarna", 61.1194, 14.6156),
    ("Gagnef", "Dalarna", 60.5917, 15.0725),
    ("Vansbro", "Dalarna", 60.5106, 14.2250),
    ("Sälen", "Dalarna", 61.1558, 13.2683),

    # Gävleborg
    ("Gävle", "Gävleborg", 60.6749, 17.1413),
    ("Sandviken", "Gävleborg", 60.6167, 16.7667),
    ("Hudiksvall", "Gävleborg", 61.7274, 17.1074),
    ("Bollnäs", "Gävleborg", 61.3482, 16.3946),
    ("Söderhamn", "Gävleborg", 61.3037, 17.0592),
    ("Ljusdal", "Gävleborg", 61.8289, 16.0914),
    ("Hofors", "Gävleborg", 60.5458, 16.2869),
    ("Ockelbo", "Gävleborg", 60.8906, 16.7183),
    ("Edsbyn", "Gävleborg", 61.3769, 15.8153),
    ("Valbo", "Gävleborg", 60.6514, 17.0189),

    # Västernorrland
    ("Sundsvall", "Västernorrland", 62.3908, 17.3069),
    ("Örnsköldsvik", "Västernorrland", 63.2909, 18.7153),
    ("Härnösand", "Västernorrland", 62.6323, 17.9379),
    ("Kramfors", "Västernorrland", 62.9317, 17.7775),
    ("Sollefteå", "Västernorrland", 63.1667, 17.2667),
    ("Timrå", "Västernorrland", 62.4869, 17.3256),
    ("Ånge", "Västernorrland", 62.5236, 15.6589),

    # Jämtland
    ("Östersund", "Jämtland", 63.1792, 14.6357),
    ("Åre", "Jämtland", 63.3990, 13.0815),
    ("Krokom", "Jämtland", 63.3264, 14.4481),
    ("Strömsund", "Jämtland", 63.8522, 15.5578),
    ("Sveg", "Jämtland", 62.0339, 14.3614),
    ("Frösön", "Jämtland", 63.1917, 14.5333),

    # Västerbotten
    ("Umeå", "Västerbotten", 63.8258, 20.2630),
    ("Skellefteå", "Västerbotten", 64.7507, 20.9528),
    ("Lycksele", "Västerbotten", 64.5954, 18.6735),
    ("Vännäs", "Västerbotten", 63.9081, 19.7536),
    ("Nordmaling", "Västerbotten", 63.5681, 19.5019),
    ("Vilhelmina", "Västerbotten", 64.6244, 16.6556),
    ("Robertsfors", "Västerbotten", 64.1917, 20.8475),

    # Norrbotten
    ("Luleå", "Norrbotten", 65.5848, 22.1567),
    ("Piteå", "Norrbotten", 65.3172, 21.4794),
    ("Boden", "Norrbotten", 65.8252, 21.6886),
    ("Kiruna", "Norrbotten", 67.8558, 20.2253),
    ("Gällivare", "Norrbotten", 67.1379, 20.6594),
    ("Kalix", "Norrbotten", 65.8553, 23.1361),
    ("Haparanda", "Norrbotten", 65.8358, 24.1367),
    ("Älvsbyn", "Norrbotten", 65.6761, 21.0022),
    ("Arvidsjaur", "Norrbotten", 65.5903, 19.1669),
    ("Jokkmokk", "Norrbotten", 66.6067, 19.8233),
]

# English / ASCII aliases
_ALIASES = {
    "gothenburg": "Göteborg",
    "goteborg": "Göteborg",
    "malmo": "Malmö",
    "orebro": "Örebro",
    "vasteras": "Västerås",
    "linkoping": "Linköping",
    "norrkoping": "Norrköping",
    "jonkoping": "Jönköping",
    "umea": "Umeå",
    "lulea": "Luleå",
    "gavle": "Gävle",
    "boras": "Borås",
    "vaxjo": "Växjö",
    "ostersund": "Östersund",
    "skovde": "Skövde",
    "taby": "Täby",
    "saltsjo-boo": "Saltsjö-Boo",
    "saltsjo - boo": "Saltsjö-Boo",
    "saltsjoboo": "Saltsjö-Boo",
    "saltsjobaden": "Saltsjöbaden",
    "jarfalla": "Järfälla",
    "nykoping": "Nyköping",
    "sodertalje": "Södertälje",
    "lidingo": "Lidingö",
    "tyreso": "Tyresö",
    "varmdo": "Värmdö",
    "akersberga": "Åkersberga",
    "norrtalje": "Norrtälje",
    "enkoping": "Enköping",
    "balsta": "Bålsta",
    "molndal": "Mölndal",
    "kungalv": "Kungälv",
    "alingsas": "Alingsås",
    "trollhattan": "Trollhättan",
    "vanersborg": "Vänersborg",
    "lidkoping": "Lidköping",
    "falkoping": "Falköping",
    "angelholm": "Ängelholm",
    "hassleholm": "Hässleholm",
    "eslov": "Eslöv",
    "kavlinge": "Kävlinge",
    "hoganas": "Höganäs",
    "bastad": "Båstad",
    "bromolla": "Bromölla",
    "ahus": "Åhus",
    "monsteras": "Mönsterås",
    "farjestaden": "Färjestaden",
    "vastervik": "Västervik",
    "strangnas": "Strängnäs",
    "koping": "Köping",
    "borlange": "Borlänge",
    "bollnas": "Bollnäs",
    "soderhamn": "Söderhamn",
    "ornskoldsvik": "Örnsköldsvik",
    "harnosand": "Härnösand",
    "skelleftea": "Skellefteå",
    "pitea": "Piteå",
    "gallivare": "Gällivare",
    "nynashamn": "Nynäshamn",
    "alvsjo": "Älvsjö",
    "hagersten": "Hägersten",
    "arsta": "Årsta",
    "skarholmen": "Skärholmen",
    "lindo": "Lindö",
    "mjolby": "Mjölby",
    "finspang": "Finspång",
    "soderkoping": "Söderköping",
    "varnamo": "Värnamo",
    "nassjo": "Nässjö",
    "tranas": "Tranås",
    "almhult": "Älmhult",
    "solvesborg": "Sölvesborg",
    "molnlycke": "Mölnlycke",
    "saffle": "Säffle",
    "arjang": "Årjäng",
    "rattvik": "Rättvik",
    "klavrestrom": "Klavreström",
}

CITY_LOOKUP = {}
for _city, _region, _lat, _lng in _CITY_ROWS:
    CITY_LOOKUP[_city.lower()] = (_city, _region, _lat, _lng)
for _alias, _target in _ALIASES.items():
    if _target.lower() in CITY_LOOKUP:
        CITY_LOOKUP[_alias.lower()] = CITY_LOOKUP[_target.lower()]

# Sort keys longest-first for substring matching
_SORTED_KEYS = sorted(CITY_LOOKUP.keys(), key=len, reverse=True)

# Swedish 2-digit postal code prefix -> Region
_POSTAL_PREFIX_TO_REGION = {
    **{f"{i:02d}": "Stockholm" for i in range(10, 20)},
    **{f"{i:02d}": "Skåne" for i in range(20, 30)},
    "30": "Halland", "31": "Halland",
    "33": "Jönköping", "34": "Kronoberg", "35": "Kronoberg", "36": "Kronoberg",
    "37": "Blekinge",
    "38": "Kalmar", "39": "Kalmar",
    **{f"{i:02d}": "Västra Götaland" for i in range(40, 48)},
    **{f"{i:02d}": "Västra Götaland" for i in range(50, 55)},
    "55": "Jönköping", "56": "Jönköping", "57": "Jönköping",
    "58": "Östergötland", "59": "Östergötland", "60": "Östergötland", "61": "Östergötland",
    "62": "Gotland",
    "63": "Södermanland", "64": "Södermanland",
    "65": "Värmland", "66": "Värmland", "67": "Värmland", "68": "Värmland",
    "69": "Örebro", "70": "Örebro", "71": "Örebro",
    "72": "Västmanland", "73": "Västmanland",
    "74": "Uppsala", "75": "Uppsala",
    "76": "Stockholm",
    "77": "Dalarna", "78": "Dalarna", "79": "Dalarna",
    "80": "Gävleborg", "81": "Gävleborg", "82": "Gävleborg",
    "83": "Jämtland", "84": "Jämtland",
    "85": "Västernorrland", "86": "Västernorrland", "87": "Västernorrland", "88": "Västernorrland", "89": "Västernorrland",
    "90": "Västerbotten", "91": "Västerbotten", "92": "Västerbotten", "93": "Västerbotten",
    "94": "Norrbotten", "95": "Norrbotten", "96": "Norrbotten", "97": "Norrbotten", "98": "Norrbotten",
}

_POSTAL_RE = re.compile(r"\b(\d{3})\s?(\d{2})\b")


def resolve_location(
    city: Optional[str] = None,
    address: Optional[str] = None,
    club: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> Tuple[str, str, Optional[float], Optional[float]]:
    """
    Resolve (city, region, lat, lng) from any combination of city, address, club, and coords.
    Always prefers real lat/lng if provided and valid inside Sweden.
    """
    valid_coords = (
        lat is not None
        and lng is not None
        and 55.0 <= lat <= 69.5
        and 10.5 <= lng <= 24.5
    )

    # 1. Direct exact city lookup
    if city:
        c_clean = re.sub(r"\s+", " ", city).strip()
        low = c_clean.lower()
        if low in CITY_LOOKUP:
            canon_city, reg, dlat, dlng = CITY_LOOKUP[low]
            return (
                canon_city,
                reg,
                lat if valid_coords else dlat,
                lng if valid_coords else dlng,
            )

    # 2. Word-boundary search across city, address, club
    combined = " | ".join(x for x in [city or "", address or "", club or ""] if x)
    combined_low = combined.lower()
    for key in _SORTED_KEYS:
        if len(key) < 3:
            continue
        if re.search(r"(?<![a-zåäö])" + re.escape(key) + r"(?![a-zåäö])", combined_low):
            canon_city, reg, dlat, dlng = CITY_LOOKUP[key]
            return (
                canon_city,
                reg,
                lat if valid_coords else dlat,
                lng if valid_coords else dlng,
            )

    # 3. Region name mention
    for reg, (rlat, rlng) in REGIONS.items():
        if reg.lower() in combined_low:
            return (
                (city or reg).strip(),
                reg,
                lat if valid_coords else rlat,
                lng if valid_coords else rlng,
            )

    # 4. Swedish 5-digit postal code fallback
    m = _POSTAL_RE.search(combined)
    if m:
        prefix = m.group(1)[:2]
        reg = _POSTAL_PREFIX_TO_REGION.get(prefix)
        if reg:
            rlat, rlng = REGIONS[reg]
            clean_city = (city or "").strip() or reg
            return (
                clean_city,
                reg,
                lat if valid_coords else rlat,
                lng if valid_coords else rlng,
            )

    # 5. If valid Sweden coordinates exist, map to nearest known city
    if valid_coords:
        best_city, best_reg, best_d = "", "", 1e9
        for c, r, clat, clng in _CITY_ROWS:
            d = (lat - clat) ** 2 + (lng - clng) ** 2
            if d < best_d:
                best_d = d
                best_city, best_reg = c, r
        return ((city or best_city).strip(), best_reg, lat, lng)

    return ((city or "").strip(), "", None, None)
