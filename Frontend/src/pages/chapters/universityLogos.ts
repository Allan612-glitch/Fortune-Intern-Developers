import logo0 from "../../assets/university-logos/knust.asset.json"
import logo1 from "../../assets/university-logos/upsa.asset.json"
import logo2 from "../../assets/university-logos/unimac.asset.json"
import logo3 from "../../assets/university-logos/ucc.asset.json"
import logo4 from "../../assets/university-logos/ug.asset.json"
import logo5 from "../../assets/university-logos/uenr.asset.json"
import logo6 from "../../assets/university-logos/wisconsin.asset.json"
import logo7 from "../../assets/university-logos/kstu.asset.json"
import logo8 from "../../assets/university-logos/gctu.asset.json"
import logo9 from "../../assets/university-logos/htu.asset.json"
import logo10 from "../../assets/university-logos/pentecost.asset.json"
import logo11 from "../../assets/university-logos/uds.asset.json"
import logo12 from "../../assets/university-logos/atu.asset.json"
import logo13 from "../../assets/university-logos/holy-spirit-college.asset.json"

// External Vercel hosting needs the absolute Lovable asset-serving origin.
const assetOrigin = "https://id-preview--0e7060b8-0443-4760-9b3e-2a238343ae64.lovable.app"

export const universityLogos: Record<string, string> = {
  "knust": `${assetOrigin}${logo0.url}`,
  "upsa": `${assetOrigin}${logo1.url}`,
  "unimac": `${assetOrigin}${logo2.url}`,
  "ucc": `${assetOrigin}${logo3.url}`,
  "ug": `${assetOrigin}${logo4.url}`,
  "uenr": `${assetOrigin}${logo5.url}`,
  "wisconsin": `${assetOrigin}${logo6.url}`,
  "kstu": `${assetOrigin}${logo7.url}`,
  "gctu": `${assetOrigin}${logo8.url}`,
  "htu": `${assetOrigin}${logo9.url}`,
  "pentecost": `${assetOrigin}${logo10.url}`,
  "uds": `${assetOrigin}${logo11.url}`,
  "atu": `${assetOrigin}${logo12.url}`,
  "holy-spirit-college": `${assetOrigin}${logo13.url}`,
}
